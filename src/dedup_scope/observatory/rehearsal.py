"""Create repeatable histogram observations for operator rehearsals."""

from copy import deepcopy
import random


def synthesize(fragments: int) -> dict:
    population = "ba" * 32
    reference = []
    challenger = []
    for number in range(fragments):
        mass = 20 + number % 7
        moved = 2 + number % 3
        reference.append({
            "id": f"part-{number:07d}",
            "bins": [[0, 500, mass], [500, 700, 16], [700, 1001, 9]],
        })
        challenger.append({
            "id": f"part-{number:07d}",
            "bins": [[0, 500, mass - moved], [500, 700, 16 + moved], [700, 800, 4], [800, 1001, 5]],
        })
    return {
        "campaign": "kb-duplicate",
        "anchor": 500,
        "low": 500,
        "high": 800,
        "reference": {"population": population, "model": "ref-17", "fold": "checked-repeats", "fragments": reference},
        "challenger": {"population": population, "model": "ref-18", "fold": "checked-repeats", "fragments": challenger},
    }


def repack(raw: dict, rng: random.Random) -> dict:
    repacked = deepcopy(raw)
    for designation in ("reference", "challenger"):
        replacement: list[dict] = []
        for fragment in repacked[designation]["fragments"]:
            a, b = [], []
            for start, end, mass in fragment["bins"]:
                take = rng.randrange(mass + 1)
                a.append([start, end, take])
                b.append([start, end, mass - take])
            replacement.extend([
                {"id": f'{fragment["id"]}-a', "bins": a},
                {"id": f'{fragment["id"]}-b', "bins": b},
            ])
        rng.shuffle(replacement)
        duplicate = deepcopy(rng.choice(replacement))
        replacement.insert(rng.randrange(len(replacement) + 1), duplicate)
        repacked[designation]["fragments"] = replacement
    return repacked


def rehearsal_inputs(rng: random.Random, cases: int):
    for index in range(cases):
        fixture = synthesize(rng.randrange(1, 12))
        if index % 3 == 0:
            for designation in ("reference", "challenger"):
                for fragment in fixture[designation]["fragments"]:
                    for bucket in fragment["bins"]:
                        bucket[2] = 0
        yield fixture, repack(fixture, rng)
