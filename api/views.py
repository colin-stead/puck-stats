from rest_framework.decorators import api_view, throttle_classes
from rest_framework.response import Response
from rest_framework import status
from rest_framework.throttling import AnonRateThrottle

from .descriptions import ensure_description
from .models import Player
from .serializers import PlayerListSerializer, PlayerDetailSerializer

WING_POSITIONS = ['LW', 'RW']
MAX_LIMIT = 30  # everyone who is ranked


class DescriptionThrottle(AnonRateThrottle):
    scope = 'description'


@api_view(['GET'])
def player_list(request):
    """
    GET /api/players
    Query params:
      ?position=Wing|Center|Defenseman  (optional)
      ?limit=10  (optional, default 10, clamped to 1-30)
    """
    position_filter = request.query_params.get('position')
    try:
        limit = int(request.query_params.get('limit', 10))
    except ValueError:
        return Response({'detail': 'limit must be an integer.'}, status=status.HTTP_400_BAD_REQUEST)
    limit = max(1, min(limit, MAX_LIMIT))

    players = Player.objects.select_related('snapshot')

    if position_filter == 'Wing':
        players = players.filter(position__in=WING_POSITIONS)
    elif position_filter == 'Center':
        players = players.filter(position='C')
    elif position_filter == 'Defenseman':
        players = players.filter(position='D')

    players = players.order_by('ranking')[:limit]
    return Response(PlayerListSerializer(players, many=True).data)


@api_view(['GET'])
def player_detail(request, nhl_id):
    """GET /api/players/<nhl_id>"""
    try:
        player = Player.objects.select_related('snapshot').prefetch_related('videos').get(nhl_id=nhl_id)
    except Player.DoesNotExist:
        return Response({'detail': 'Player not found.'}, status=status.HTTP_404_NOT_FOUND)

    return Response(PlayerDetailSerializer(player).data)


@api_view(['GET'])
@throttle_classes([DescriptionThrottle])
def player_description(request, nhl_id):
    """
    GET /api/players/<nhl_id>/description
    Separate from player_detail because the first view after a weekly refresh waits on
    Gemini. Returns an empty description if generation fails or is already in progress.
    """
    try:
        player = Player.objects.select_related('snapshot').get(nhl_id=nhl_id)
    except Player.DoesNotExist:
        return Response({'detail': 'Player not found.'}, status=status.HTTP_404_NOT_FOUND)

    return Response({'description': ensure_description(player)})
