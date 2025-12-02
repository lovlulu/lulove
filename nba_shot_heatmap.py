#!/usr/bin/env python3
"""Generate an NBA player's shot chart heatmap for a given season.

Example:
    python nba_shot_heatmap.py "Stephen Curry" --season 2023-24 --outfile curry.png

Dependencies:
    pip install nba_api pandas matplotlib seaborn
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from typing import Optional

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns
from nba_api.stats.endpoints import shotchartdetail
from nba_api.stats.static import players, teams
from requests.exceptions import RequestException


@dataclass(frozen=True)
class ShotChartConfig:
    player: str
    season: str
    season_type: str = "Regular Season"
    team: Optional[str] = None
    outfile: str = "shot_heatmap.png"


def parse_args() -> ShotChartConfig:
    parser = argparse.ArgumentParser(
        description="Render an NBA player's shot heatmap for a season.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("player", help="Player full name, e.g. 'Stephen Curry'")
    parser.add_argument(
        "--season",
        default="2023-24",
        help="Season in YYYY-YY format as expected by stats.nba.com",
    )
    parser.add_argument(
        "--season-type",
        default="Regular Season",
        choices=[
            "Regular Season",
            "Playoffs",
            "Pre Season",
            "All Star",
        ],
        help="Season type filter used by stats.nba.com",
    )
    parser.add_argument(
        "--team",
        default=None,
        help="Optional team full name to filter, e.g. 'Golden State Warriors'",
    )
    parser.add_argument(
        "--outfile",
        default="shot_heatmap.png",
        help="Where to save the generated heatmap",
    )
    args = parser.parse_args()
    return ShotChartConfig(
        player=args.player,
        season=args.season,
        season_type=args.season_type,
        team=args.team,
        outfile=args.outfile,
    )


def resolve_player_id(player_name: str) -> int:
    matches = players.find_players_by_full_name(player_name)
    if not matches:
        raise ValueError(f"Could not find player named '{player_name}'")
    if len(matches) > 1:
        print(
            f"Warning: multiple players matched '{player_name}', using {matches[0]['full_name']}.",
            file=sys.stderr,
        )
    return matches[0]["id"]


def resolve_team_id(team_name: Optional[str]) -> int:
    if not team_name:
        return 0
    matches = teams.find_teams_by_full_name(team_name)
    if not matches:
        raise ValueError(f"Could not find team named '{team_name}'")
    if len(matches) > 1:
        print(
            f"Warning: multiple teams matched '{team_name}', using {matches[0]['full_name']}.",
            file=sys.stderr,
        )
    return matches[0]["id"]


def fetch_shot_data(cfg: ShotChartConfig) -> pd.DataFrame:
    player_id = resolve_player_id(cfg.player)
    team_id = resolve_team_id(cfg.team)
    try:
        response = shotchartdetail.ShotChartDetail(
            team_id=team_id,
            player_id=player_id,
            season_nullable=cfg.season,
            season_type_all_star=cfg.season_type,
            context_measure_simple="FGA",
        )
    except RequestException as exc:
        raise RuntimeError(f"Failed to reach stats.nba.com: {exc}") from exc

    data_frames = response.get_data_frames()
    if not data_frames:
        raise RuntimeError("stats.nba.com returned no data frames")
    shots = data_frames[0]
    if shots.empty:
        raise ValueError(
            f"No shots for {cfg.player} in {cfg.season} ({cfg.season_type})"
            + (f" with {cfg.team}" if cfg.team else "")
        )
    return shots


def draw_half_court(ax: plt.Axes) -> None:
    """Add basic half-court lines to the chart."""
    # Hoop
    hoop = plt.Circle((0, 0), radius=7.5, linewidth=2, color="#ffffff", fill=False)
    # Backboard
    backboard = plt.Rectangle((-30, -7.5), 60, 0, linewidth=2, color="#ffffff")
    # Paint
    lane = plt.Rectangle((-80, -47.5), 160, 190, linewidth=2, color="#ffffff", fill=False)
    inner_lane = plt.Rectangle((-60, -47.5), 120, 190, linewidth=2, color="#ffffff", fill=False)
    free_throw = plt.Circle((0, 142.5), 60, linewidth=2, color="#ffffff", fill=False)
    free_throw_dash = plt.Circle(
        (0, 142.5), 60, linewidth=2, color="#ffffff", fill=False, linestyle="dashed"
    )
    # Restricted area
    restricted = plt.Circle((0, 0), 40, linewidth=2, color="#ffffff", fill=False)
    # Three point line
    corner_three = plt.Rectangle((-220, -47.5), 0, 140, linewidth=2, color="#ffffff")
    corner_three2 = plt.Rectangle((220, -47.5), 0, 140, linewidth=2, color="#ffffff")
    arc = plt.Circle((0, 0), 238.25, linewidth=2, color="#ffffff", fill=False)
    # Half court
    half_court = plt.Circle((0, 422.5), 60, linewidth=2, color="#ffffff", fill=False)

    elements = [
        hoop,
        backboard,
        lane,
        inner_lane,
        free_throw,
        free_throw_dash,
        restricted,
        corner_three,
        corner_three2,
        arc,
        half_court,
    ]
    for element in elements:
        ax.add_patch(element)

    ax.plot([-250, 250], [-47.5, -47.5], linewidth=2, color="#ffffff")  # Baseline


def render_heatmap(shots: pd.DataFrame, cfg: ShotChartConfig) -> None:
    shots = shots.dropna(subset=["LOC_X", "LOC_Y"])
    if shots.empty:
        raise ValueError("Shot dataset is empty after dropping NaN coordinates")

    plt.style.use("dark_background")
    fig, ax = plt.subplots(figsize=(8, 7))
    draw_half_court(ax)

    sns.kdeplot(
        data=shots,
        x="LOC_X",
        y="LOC_Y",
        fill=True,
        thresh=0.05,
        levels=100,
        cmap="inferno",
        alpha=0.8,
        ax=ax,
        clip=[(-250, 250), (-47.5, 422.5)],
    )

    made = shots[shots["SHOT_MADE_FLAG"] == 1]
    ax.scatter(
        made["LOC_X"],
        made["LOC_Y"],
        s=10,
        c="#7fff00",
        alpha=0.3,
        label="Made shot",
    )

    ax.set_xlim(-250, 250)
    ax.set_ylim(-47.5, 422.5)
    ax.set_xticks([])
    ax.set_yticks([])
    ax.set_title(
        f"{cfg.player} Shot Heatmap\n{cfg.season} • {cfg.season_type}"
        + (f" • {cfg.team}" if cfg.team else ""),
        fontsize=14,
    )
    ax.legend(loc="upper right", frameon=False)
    fig.tight_layout()
    fig.savefig(cfg.outfile, dpi=200, bbox_inches="tight", facecolor=fig.get_facecolor())
    plt.close(fig)


def main() -> None:
    cfg = parse_args()
    try:
        shots = fetch_shot_data(cfg)
        render_heatmap(shots, cfg)
    except Exception as exc:  # noqa: BLE001
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)
    print(f"Saved heatmap to {cfg.outfile}")


if __name__ == "__main__":
    main()
