"""
YouTube clips for the player page, picked by the weekly refresh. Slots are filled from
CHANNEL_HANDLES first (this season's videos, then older ones), then from a regular search.

Searches are limited to 100 a day, so channels are never searched per player. Their uploads
are listed instead (a separate, much larger quota) and matched to player names in memory.
"""
import logging
import os
import re
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import requests
from django.db import transaction
from django.utils import timezone

from .models import PlayerVideo

logger = logging.getLogger(__name__)

YOUTUBE_API_URL = "https://www.googleapis.com/youtube/v3/"

# In priority order.
CHANNEL_HANDLES = (
    "bigheadhockey",
    "HecticHockey",
    "hockeypsychology",
    "AlongTheIceHockey",
    "EckHockey",
    "TGWTGHockey",
    "conscious_hockey",
    "ConsciousHockeyFilmRoom",
    "jimmyhockey",
    "ALZHockey",
    "virtualhockeyscout",
)

CLIPS_PER_PLAYER = 3
SHORTS_MAX_SECONDS = 180
SEASON_START_MONTH = 10
INTRO_LENGTH = 100  # how far into a description to look for who the video is about
PAGE_SIZE = 50  # the most the API returns, or accepts ids for, in one call


def refresh_clips(players, skater_names=()):
    """
    Replace each player's clips and return how many were stored. Never raises.
    `skater_names` are all NHL skaters, ranked or not (see _match_players).
    """
    # YouTube's terms: stored results must be refreshed or deleted within 30 days.
    PlayerVideo.objects.filter(
        fetched_at__lt=timezone.now() - timedelta(days=PlayerVideo.MAX_AGE_DAYS)
    ).delete()

    if not os.environ.get("YOUTUBE_API_KEY"):
        logger.warning("YOUTUBE_API_KEY is not set; skipping clips.")
        return 0

    try:
        return _refresh_clips(list(players), skater_names)
    except Exception:
        logger.exception("Refreshing clips failed; the remaining players keep their old ones.")
        return 0


def _refresh_clips(players, skater_names):
    uploads = _fetch_channel_uploads()
    matches = _match_players(players, uploads, skater_names)
    playable = _playable_titles({v["id"] for found in matches.values() for v in found})

    stored = 0
    search_works = True
    for player in players:
        # Matches are already in priority order.
        clips = [v["id"] for v in matches[player.pk] if v["id"] in playable][:CLIPS_PER_PLAYER]
        titles = playable

        if len(clips) < CLIPS_PER_PLAYER:
            if search_works:
                try:
                    found = _search(player.name)
                    clips += [i for i in found if i not in clips][:CLIPS_PER_PLAYER - len(clips)]
                    titles = {**found, **playable}
                except requests.RequestException as exc:
                    # Most likely the daily quota, so don't try the other players.
                    logger.warning("YouTube search failed: %s", exc)
                    search_works = False
            if not search_works and player.videos.exists():
                continue

        with transaction.atomic():
            player.videos.all().delete()
            PlayerVideo.objects.bulk_create(
                PlayerVideo(
                    player=player,
                    youtube_url=f"https://www.youtube.com/embed/{video_id}",
                    title=titles[video_id],
                    display_order=order,
                )
                for order, video_id in enumerate(clips)
            )
        stored += len(clips)
    return stored


# ------------------------------------------------------------------
# Channels
# ------------------------------------------------------------------

def _season_start():
    """Most recent October 1. In the summer that is the season that just ended."""
    today = date.today()
    year = today.year if today.month >= SEASON_START_MONTH else today.year - 1
    return date(year, SEASON_START_MONTH, 1).isoformat()


def _fetch_channel_uploads():
    """Every upload, in channel order, then newest first."""
    with ThreadPoolExecutor(max_workers=5) as pool:
        channels = list(pool.map(_fetch_uploads, CHANNEL_HANDLES))

    uploads = []
    for channel in channels:
        uploads += sorted(channel, key=lambda v: v["published"], reverse=True)
    return uploads


def _fetch_uploads(handle):
    try:
        channel = _get("channels", part="contentDetails", forHandle=f"@{handle}")["items"][0]
        params = {
            "part": "snippet,contentDetails",
            "playlistId": channel["contentDetails"]["relatedPlaylists"]["uploads"],
            "maxResults": PAGE_SIZE,
        }
        uploads = []
        while True:
            page = _get("playlistItems", **params)
            uploads += [
                {
                    "id": item["contentDetails"]["videoId"],
                    # ISO 8601, so it sorts and compares as text. Missing on private videos.
                    "published": item["contentDetails"].get("videoPublishedAt", ""),
                    "title": item["snippet"]["title"],
                    "description": item["snippet"]["description"],
                }
                for item in page["items"]
            ]
            if not page.get("nextPageToken"):
                return uploads
            params["pageToken"] = page["nextPageToken"]
    except (requests.RequestException, LookupError) as exc:
        logger.warning("Skipping YouTube channel @%s: %r", handle, exc)
        return []


# ------------------------------------------------------------------
# Matching
# ------------------------------------------------------------------

def _match_players(players, uploads, skater_names=()):
    """
    {player pk: uploads about them, best first}. This season's come before older ones, and
    within each of those, title matches come before description matches.

    `skater_names` are all NHL skaters, so that a video about someone who isn't ranked doesn't
    go to a ranked player it also mentions.
    """
    season_start = _season_start()
    players_by_name = {_words(p.name): p.pk for p in players}
    names = {*players_by_name, *(_words(name) for name in skater_names)}
    ranked = {p.pk: [] for p in players}
    for upload in uploads:
        older = upload["published"] < season_start
        title, description = _words(upload["title"]), _words(upload["description"])
        subjects = [name for name in names if _is_titled_about(name, title, description)]
        from_description = not subjects
        if from_description:
            # Descriptions often list many players; the first one named is the likely subject.
            intro = _intro(upload["description"])
            found = [(intro.find(name), name) for name in names if name in intro]
            if found and min(found)[0] < INTRO_LENGTH:
                subjects = [min(found)[1]]
        for name in subjects:
            if name in players_by_name:
                ranked[players_by_name[name]].append(((older, from_description), upload))
    return {
        pk: [upload for _, upload in sorted(found, key=lambda m: m[0])]  # stable
        for pk, found in ranked.items()
    }


def _intro(description):
    """The description without links, sponsor lines (which contain links) and hashtags."""
    lines = [line for line in description.splitlines() if not re.search(r"https?://|www\.", line)]
    return _words(re.sub(r"#\S+", "", " ".join(lines)))


def _words(text):
    """Lowercase ASCII words with a space at each end, so `in` only matches whole words."""
    text = text.replace("\u2019", "'")  # or "McDavid\u2019s" would become "mcdavids"
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return f" {re.sub(r'[^a-z0-9]+', ' ', ascii_text.lower()).strip()} "


def _is_titled_about(name, title, description):
    """A last name alone isn't enough: several ranked players share one (Hughes, Tkachuk)."""
    last_name = f" {name.strip().split(' ', 1)[-1]} "
    return name in title or (last_name in title and name in description)


# ------------------------------------------------------------------
# YouTube API
# ------------------------------------------------------------------

def _get(resource, **params):
    resp = requests.get(
        YOUTUBE_API_URL + resource,
        params=params,
        # A header rather than ?key=, which would end up in logged error URLs.
        headers={"x-goog-api-key": os.environ["YOUTUBE_API_KEY"]},
        timeout=20,
    )
    resp.raise_for_status()
    return resp.json()


def _search(name):
    """{video id: title} of playable results, those with the player's name in the title first."""
    results = _get(
        "search", part="snippet", type="video", videoEmbeddable="true",
        maxResults=25, q=f"{name} NHL highlights",
    )
    ids = [item["id"]["videoId"] for item in results["items"]]
    titles = _playable_titles(ids)
    ranked = sorted(
        (i for i in ids if i in titles),
        key=lambda i: _words(name) not in _words(titles[i]),  # stable: keeps YouTube's order
    )
    return {i: titles[i] for i in ranked}


def _playable_titles(video_ids):
    """{video id: title}, leaving out Shorts and videos that can't be embedded."""
    video_ids = list(video_ids)
    titles = {}
    for start in range(0, len(video_ids), PAGE_SIZE):
        page = _get(
            "videos", part="snippet,contentDetails,status",
            id=",".join(video_ids[start:start + PAGE_SIZE]),
        )
        for item in page["items"]:
            seconds = _seconds(item["contentDetails"].get("duration", ""))
            if item["status"].get("embeddable") and seconds > SHORTS_MAX_SECONDS:
                titles[item["id"]] = item["snippet"]["title"]
    return titles


def _seconds(duration):
    """Parse YouTube's ISO 8601 durations, e.g. PT1H2M3S. Live streams (P0D) come out as 0."""
    match = re.fullmatch(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", duration)
    if not match:
        return 0
    days, hours, minutes, seconds = (int(part or 0) for part in match.groups())
    return ((days * 24 + hours) * 60 + minutes) * 60 + seconds
