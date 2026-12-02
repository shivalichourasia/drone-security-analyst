"""Frame description -> structured detections.

This is the 'perception' stage. In production the text would come from a VLM (BLIP-2, LLaVA,
Claude/GPT vision ...). Here descriptions are simulated, and this module is a deterministic,
rule-based parser so the whole pipeline is reproducible and unit-testable offline.
The `Extractor` interface is deliberately tiny so an LLM-backed implementation can replace it.
"""
from __future__ import annotations

import re
from typing import List, Protocol

from .models import Detection, Frame

TOKEN_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")

COLORS = {"red", "blue", "green", "white", "black", "grey", "gray", "silver", "yellow", "orange", "brown"}
MAKES = {"ford", "toyota", "honda", "chevrolet", "tesla", "bmw", "nissan", "mahindra", "tata",
         "maruti", "hyundai", "suzuki", "audi", "mercedes", "volkswagen", "kia"}
VEHICLE_WORDS = {"truck", "pickup", "sedan", "car", "van", "suv", "motorcycle", "bike", "bus",
                 "jeep", "lorry", "tractor", "vehicle", "hatchback"}
VTYPE_NORM = {"pickup": "truck", "lorry": "truck", "jeep": "suv", "bike": "motorcycle", "hatchback": "car"}
MODEL_KIND = {"f150": "truck", "f250": "truck", "silverado": "truck", "hilux": "truck", "camry": "sedan",
              "civic": "sedan", "corolla": "sedan", "swift": "car", "creta": "suv", "fortuner": "suv",
              "scorpio": "suv", "innova": "van", "transit": "van"}
PERSON_WORDS = {"person", "persons", "man", "men", "woman", "women", "people", "intruder", "intruders",
                "individual", "individuals", "guard", "courier", "worker", "workers", "visitor",
                "visitors", "pedestrian", "figure", "stranger"}
PLURAL_PEOPLE = {"people", "men", "women", "persons", "individuals", "visitors", "workers", "intruders"}
ANIMAL_WORDS = {"dog", "cat", "deer", "fox", "monkey", "cow", "bird", "animal", "boar"}
HAZARD_WORDS = {"fire", "smoke", "flames", "flooding", "leak"}
NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
NEGATORS = {"no", "without", "zero"}

ZONES = ["main gate", "front gate", "back gate", "back door", "front door", "north fence", "south fence",
         "east fence", "west fence", "storage shed", "parking lot", "driveway", "garage", "rooftop",
         "backyard", "perimeter"]
ZONE_ALIASES = {"front gate": "main gate"}

ATTR_ITEMS = ["bolt cutter", "crowbar", "ladder", "weapon", "knife", "gun", "backpack", "bag", "mask",
              "hoodie", "uniform", "parcel", "flashlight"]

# canonical activity -> trigger words. Order = priority (most security-relevant first).
ACTIVITIES = [
    ("climb", {"climbing", "climbs", "scaling", "jumping", "jumps"}),
    ("tamper", {"tampering", "forcing", "prying", "cutting", "breaking", "picking"}),
    ("loiter", {"loitering", "loiters", "lingering", "lingers", "pacing", "waiting", "standing", "lurking"}),
    ("enter", {"enters", "entering", "entered", "arrives", "arriving", "arrived"}),
    ("exit", {"exits", "exiting", "exited", "leaves", "leaving", "left", "departs", "departing"}),
    ("park", {"parked", "parks", "parking", "stationary", "idle"}),
    ("run", {"running", "runs", "sprinting"}),
    ("deliver", {"delivering", "delivers", "delivery"}),
    ("walk", {"walking", "walks", "strolling"}),
]
ZONE_WORDS = {w for z in ZONES for w in z.split()}


class Extractor(Protocol):
    def extract(self, frame: Frame) -> List[Detection]: ...


def _normalise_model(tok: str) -> str:
    return tok.replace("-", "")


def _display_model(model: str) -> str:
    return model.upper() if any(c.isdigit() for c in model) else model.title()


class RuleBasedExtractor:
    """Deterministic parser. Multiple objects with *different* activities should be separated by ';'."""

    def extract(self, frame: Frame) -> List[Detection]:
        out: List[Detection] = []
        for clause in re.split(r"[;\n.]+", frame.description):
            clause = clause.strip()
            if clause:
                out.extend(self._clause(clause, frame))
        return out

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _zone(clause: str, fallback: str) -> str:
        """Earliest-mentioned known zone wins; otherwise the zone the drone camera is covering."""
        low, best = clause.lower(), None
        for z in sorted(ZONES, key=len, reverse=True):
            m = re.search(rf"\b{re.escape(z)}\b", low)
            if m and (best is None or m.start() < best[0]):
                best = (m.start(), z)
        return ZONE_ALIASES.get(best[1], best[1]) if best else fallback

    @staticmethod
    def _activity(tokens: List[str]) -> str:
        tset = set(tokens)
        for name, words in ACTIVITIES:
            if tset & words:
                return name
        return "present"

    @staticmethod
    def _attrs(clause: str) -> tuple:
        low = clause.lower()
        found = []
        for item in ATTR_ITEMS:
            if re.search(rf"\b{item}s?\b", low) and item not in found:
                found.append(item)
        return tuple(found)

    @staticmethod
    def _count(tokens: List[str], start: int, plural: bool = False) -> int:
        if start > 0 and tokens[start - 1] in NUMBERS:
            return NUMBERS[tokens[start - 1]]
        return 2 if plural else 1

    @staticmethod
    def _negated(tokens: List[str], start: int) -> bool:
        return any(t in NEGATORS for t in tokens[max(0, start - 2):start])

    # ------------------------------------------------------------------ main
    def _clause(self, clause: str, frame: Frame) -> List[Detection]:
        tokens = [_normalise_model(t) if any(c.isdigit() for c in t) else t
                  for t in TOKEN_RE.findall(clause.lower())]
        zone = self._zone(clause, frame.telemetry.location)
        activity = self._activity(tokens)
        attrs = self._attrs(clause)
        dets: List[Detection] = []

        def mk(kind, label, display, n=1, **kw):
            for _ in range(n):
                dets.append(Detection(frame.frame_id, frame.ts, kind, label, display, zone,
                                      activity, attributes=attrs, **kw))

        vehicle_tokens = COLORS | MAKES | VEHICLE_WORDS | set(MODEL_KIND)
        i = 0
        while i < len(tokens):
            t = tokens[i]
            # ---- vehicles: a run of colour / make / model / vehicle-word tokens
            if t in vehicle_tokens and (t not in COLORS or (i + 1 < len(tokens) and tokens[i + 1] in vehicle_tokens)):
                j, prev = i, ""
                while j < len(tokens):
                    tk = tokens[j]
                    if tk in vehicle_tokens or (prev in MAKES and any(c.isdigit() for c in tk)):
                        prev = tk
                        j += 1
                    else:
                        break
                run = tokens[i:j]
                if any(r in MAKES or r in VEHICLE_WORDS or r in MODEL_KIND or any(c.isdigit() for c in r)
                       for r in run) and not self._negated(tokens, i):
                    color = next((r for r in run if r in COLORS), "")
                    make = next((r for r in run if r in MAKES), "")
                    model = next((r for r in run if r in MODEL_KIND or
                                  (make and r not in COLORS | MAKES | VEHICLE_WORDS and any(c.isdigit() for c in r))), "")
                    vword = next((r for r in run if r in VEHICLE_WORDS), "")
                    vtype = VTYPE_NORM.get(vword, vword) or MODEL_KIND.get(model, "") or "vehicle"
                    ident = [p for p in (color, make, model) if p] or [vtype]
                    if make and not model and vword:
                        ident.append(vtype)
                    elif not make and not model:
                        ident = [p for p in (color, vtype) if p]
                    disp = " ".join(
                        [color.title()] * bool(color) + [make.title()] * bool(make)
                        + [_display_model(model)] * bool(model)
                        + ([vtype.upper() if vtype == "suv" else vtype.title()] if not model and (vword or not make) else []))
                    mk("vehicle", " ".join(ident), disp, self._count(tokens, i), subtype=vtype,
                       color=color, make=make, model=model)
                i = max(j, i + 1)
                continue
            # ---- people
            if t in PERSON_WORDS:
                if not self._negated(tokens, i):
                    mk("person", "person", "Person", self._count(tokens, i, t in PLURAL_PEOPLE), subtype="person")
            # ---- animals
            elif t in ANIMAL_WORDS:
                if not self._negated(tokens, i):
                    mk("animal", t, t.title(), 1, subtype=t)
            # ---- hazards
            elif t in HAZARD_WORDS:
                if not self._negated(tokens, i):
                    mk("hazard", t, t.title(), 1, subtype=t)
            i += 1
        return dets
