from datetime import timedelta

from django.db import models
from django.utils import timezone


class Player(models.Model):
    # LW/RW stored for display; the API filter for "Wing" maps to position__in=['LW','RW']
    POSITION_CHOICES = [
        ('C', 'Center'),
        ('LW', 'Left Wing'),
        ('RW', 'Right Wing'),
        ('D', 'Defenseman'),
    ]

    # Identity
    nhl_id = models.IntegerField(unique=True)
    name = models.CharField(max_length=200)
    number = models.IntegerField(default=0)
    position = models.CharField(max_length=3, choices=POSITION_CHOICES)
    team = models.CharField(max_length=100)
    headshot_url = models.CharField(max_length=500, blank=True)

    # Current ranking
    ranking = models.IntegerField()  # overall, 1-30
    position_rank = models.IntegerField(default=0)  # within C / W / D, 1-10
    iq_score = models.FloatField(default=0.0)

    # Current season stats (NHL API)
    games = models.IntegerField(default=0)
    goals = models.IntegerField(default=0)
    assists = models.IntegerField(default=0)
    primary_assists = models.IntegerField(default=0)
    points = models.IntegerField(default=0)
    plus_minus = models.IntegerField(default=0)
    time_on_ice_per_game = models.FloatField(default=0.0)  # minutes

    # Per-60 stats (computed before saving)
    points_per_60 = models.FloatField(default=0.0)
    primary_assists_per_60 = models.FloatField(default=0.0)
    plus_minus_per_60 = models.FloatField(default=0.0)

    # Advanced stats (MoneyPuck)
    corsi_percentage = models.FloatField(default=0.0)
    xgoals_percentage = models.FloatField(default=0.0)
    xgoals_against_per_60 = models.FloatField(default=0.0)
    penalty_minutes = models.IntegerField(default=0)

    # AI-generated scouting report, refreshed weekly
    description = models.TextField(blank=True)
    # Last time Gemini was called for it; limits retries (see descriptions.py)
    description_attempted_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['ranking']

    def __str__(self):
        return f"#{self.ranking} {self.name} ({self.team})"

    @property
    def position_category(self):
        return {'C': 'Center', 'LW': 'Wing', 'RW': 'Wing', 'D': 'Defenseman'}.get(self.position, 'Wing')

    @property
    def _total_hours(self):
        return (self.time_on_ice_per_game / 60) * self.games

    @property
    def toi_bonus_threshold(self):
        """Minutes per game at which the elite ice-time bonus starts."""
        return 23.0 if self.position == 'D' else 21.0

    def iq_breakdown(self):
        """
        Each stat's value and its effect on iq_score. The effects add up to the score.
        Uses the stored per-60 fields, which compute_iq_score() sets first.
        """
        hours = self._total_hours
        penalty_minutes_per_60 = round(self.penalty_minutes / hours, 2) if hours else 0.0
        parts = [
            {'stat': stat, 'value': value, 'weight': weight, 'effect': value * weight}
            for stat, value, weight in [
                ('corsi_percentage', self.corsi_percentage, 0.20),
                ('xgoals_percentage', self.xgoals_percentage, 0.15),
                ('points_per_60', self.points_per_60, 0.20),
                ('primary_assists_per_60', self.primary_assists_per_60, 0.15),
                ('plus_minus_per_60', self.plus_minus_per_60, 0.10),
                ('penalty_minutes_per_60', penalty_minutes_per_60, -0.15),
                ('xgoals_against_per_60', self.xgoals_against_per_60, -0.10),
            ]
        ]
        # The ice-time bonus isn't a simple weight, so it has none.
        toi, threshold = self.time_on_ice_per_game, self.toi_bonus_threshold
        toi_bonus = 2.0 + (toi - threshold) * 0.10 if toi >= threshold else 0.0
        parts.append({
            'stat': 'time_on_ice_per_game', 'value': toi, 'weight': None, 'effect': toi_bonus,
        })
        return parts

    def compute_iq_score(self):
        """
        TopShelfIQ Formula:
          Points per 60          × 0.20  (positive)
          Primary Assists per 60 × 0.15  (positive)
          Corsi%                 × 0.20  (positive)
          xGoals%                × 0.15  (positive)
          Plus/Minus per 60      × 0.10  (positive)
          Elite TOI bonus        2.0 base + 0.10/min above threshold (positive)
            — Forwards ≥21 min/game, Defensemen ≥23 min/game
          Penalty Min per 60     × 0.15  (negative)
          xGoals Against per 60  × 0.10  (negative)
        """
        hours = self._total_hours
        if hours:
            self.points_per_60 = round(self.points / hours, 2)
            self.primary_assists_per_60 = round(self.primary_assists / hours, 2)
            self.plus_minus_per_60 = round(self.plus_minus / hours, 2)

        self.iq_score = round(sum(part['effect'] for part in self.iq_breakdown()), 2)
        return self.iq_score

    def save(self, *args, **kwargs):
        self.compute_iq_score()
        # update_or_create() saves only the fields it was given, so add the computed ones.
        if kwargs.get('update_fields') is not None:
            kwargs['update_fields'] = {
                *kwargs['update_fields'],
                'points_per_60', 'primary_assists_per_60', 'plus_minus_per_60', 'iq_score',
            }
        super().save(*args, **kwargs)


class PlayerWeeklySnapshot(models.Model):
    """
    One row per player, overwritten in place each new week (no history is kept, to keep
    the DB tiny). Holds last week's rank, the streak, and the season totals as they stood
    at the start of the current week; weekly stats = Player totals - these baselines.
    Baselines are null for a player who entered the rankings this week, or if the
    previous week had no refresh.
    """
    player = models.OneToOneField(Player, on_delete=models.CASCADE, related_name='snapshot')
    week = models.IntegerField()  # (date.toordinal() - 1) // 7, so consecutive weeks differ by 1
    consecutive_weeks = models.IntegerField(default=1)
    previous_ranking = models.IntegerField(null=True, blank=True)
    start_goals = models.IntegerField(null=True, blank=True)
    start_assists = models.IntegerField(null=True, blank=True)
    start_points = models.IntegerField(null=True, blank=True)
    start_plus_minus = models.IntegerField(null=True, blank=True)

    def __str__(self):
        return f"{self.player.name} — week {self.week}, {self.consecutive_weeks} straight"


class PlayerVideo(models.Model):
    """YouTube clips for a player, shown on the detail page. Filled by clips.py."""
    MAX_AGE_DAYS = 30  # YouTube's terms don't allow keeping API results longer than this

    player = models.ForeignKey(Player, on_delete=models.CASCADE, related_name='videos')
    youtube_url = models.CharField(max_length=500)
    title = models.CharField(max_length=200, blank=True)
    display_order = models.IntegerField(default=0)
    fetched_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['display_order']

    @property
    def is_expired(self):
        return self.fetched_at < timezone.now() - timedelta(days=self.MAX_AGE_DAYS)

    def __str__(self):
        return f"{self.player.name} — {self.title or self.youtube_url}"
