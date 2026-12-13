"""Agents for the shared-world encounter simulation.

Two groups act in one world each tick: people (Visitor, Bystanders, Ranger) and
wildlife (Animal). People -> animal stress; animal behaviour -> crowd size and
reports. All numeric constants that are not legally sourced are MODELLING
ASSUMPTIONS and are injected via the `params` dict (see sim.MODELLING_ASSUMPTIONS).

Geometry is a 1-D beach axis: the animal starts at position 0 and retreats in the
positive direction; people approach from the negative side. Distances are metres.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from random import Random
from typing import Optional

from .species import SpeciesProfile

# Behaviour states, in escalation order.
STATES = ["resting", "alert", "moving_away", "fleeing", "defensive", "left_scene"]


@dataclass
class Event:
    t: float
    type: str
    actor: str
    text: str

    def to_dict(self) -> dict:
        return {"t": round(self.t, 1), "type": self.type, "actor": self.actor, "text": self.text}


@dataclass
class World:
    """Shared state all agents read and write each tick."""

    t: float = 0.0
    visitor_pos: float = 0.0  # set by sim from species start distance
    animal_pos: float = 0.0
    dog_pos: Optional[float] = None  # None until dog_off_leash
    dog_present: bool = False  # dog on leash at visitor's side (branch has a dog)
    crowd: int = 0
    stress: float = 0.0
    animal_state: str = "resting"
    has_pup: bool = False
    ranger_reported: bool = False
    ranger_report_t: Optional[float] = None
    ranger_arrived: bool = False
    visitor_action: str = "observe"
    touch_contact: bool = False
    feed_attempted: bool = False
    drone_airborne: bool = False  # aerial stressor: ignores the ground buffer
    noise_on: bool = False        # loud music/speaker near the scene
    group_size: int = 0           # friends who arrived WITH the visitor (joins crowd)
    events: list[Event] = field(default_factory=list)

    @property
    def visitor_distance(self) -> float:
        return abs(self.animal_pos - self.visitor_pos)

    @property
    def dog_distance(self) -> Optional[float]:
        if self.dog_pos is None:
            return None
        return abs(self.animal_pos - self.dog_pos)

    def emit(self, type_: str, actor: str, text: str) -> None:
        self.events.append(Event(self.t, type_, actor, text))


class Visitor:
    """Runs the what-if as a timed action plan."""

    def __init__(self, plan: list[dict], species: SpeciesProfile, params: dict, rng: Random):
        self.plan = sorted(plan, key=lambda a: a["t"])
        self.species = species
        self.params = params
        self.rng = rng
        self.pending = list(self.plan)
        self.move_target_m: Optional[float] = None  # desired distance from animal
        self.move_speed: float = 0.0
        self.spike = 0.0  # one-tick stress spike from actions

    def update(self, w: World, dt: float) -> None:
        self.spike = 0.0
        noun = self.species.animal_noun
        vis = self.species.visitor_noun
        while self.pending and self.pending[0]["t"] <= w.t:
            a = self.pending.pop(0)
            name, p = a["action"], a.get("params", {})
            w.visitor_action = name
            if name == "observe":
                far = w.visitor_distance >= self.species.rule_for(w.has_pup).min_distance_m
                how = "through a zoom lens" if far else "from close range"
                w.emit("human_action", "visitor", f"The {vis} stays put and watches the {noun} {how}.")
            elif name == "approach":
                self.move_target_m = float(p.get("target_m", 3.0))
                self.move_speed = float(p.get("speed", self.params["visitor_speed_m_s"]))
                w.emit("human_action", "visitor", f"The {vis} walks toward the {noun}.")
            elif name == "retreat":
                self.move_target_m = float(p.get("target_m", self.species.start_distance_m))
                self.move_speed = float(p.get("speed", self.params["visitor_speed_m_s"]))
                w.emit("human_action", "visitor", f"The {vis} backs away from the {noun}.")
            elif name == "selfie":
                w.emit("human_action", "visitor", f"The {vis} turns their back to the {noun}, holds up a phone and takes a selfie.")
                if w.visitor_distance < self.species.rule_for(w.has_pup).min_distance_m:
                    self.spike += self.params["stress_spike_selfie"]
            elif name == "touch":
                if w.visitor_distance <= self.params["touch_reach_m"] and w.animal_state != "left_scene":
                    w.touch_contact = True
                    self.spike += self.params["stress_spike_touch"]
                    w.emit("human_action", "visitor", f"The {vis} crouches and touches the {noun}'s back.")
                else:
                    w.emit("human_action", "visitor", f"The {vis} reaches out, but the {noun} is out of reach.")
            elif name == "feed":
                w.feed_attempted = True
                self.spike += self.params["stress_spike_feed"]
                w.emit("human_action", "visitor", f"The {vis} tosses food toward the {noun}.")
            elif name == "dog_off_leash":
                if w.dog_present and w.dog_pos is None:
                    w.dog_pos = w.visitor_pos
                    w.emit("human_action", "visitor", f"The {vis} unclips the dog's leash; the dog runs toward the {noun}.")
            elif name == "drone":
                if not w.drone_airborne:
                    w.drone_airborne = True
                    self.spike += self.params["stress_spike_drone_launch"]
                    w.emit("human_action", "visitor",
                           f"The {vis} launches a small camera drone; it buzzes low over the {noun}.")
            elif name == "play_music":
                if not w.noise_on:
                    w.noise_on = True
                    self.spike += self.params["stress_spike_music"]
                    w.emit("human_action", "visitor",
                           f"The {vis} sets down a speaker and turns up loud music near the {noun}.")
            else:
                raise ValueError(f"Unknown action: {name}")

        # Movement toward/away from the animal's current position.
        if self.move_target_m is not None:
            desired = w.animal_pos - self.move_target_m
            delta = desired - w.visitor_pos
            step = max(-self.move_speed * dt, min(self.move_speed * dt, delta))
            w.visitor_pos += step
            if abs(delta) < 0.1:
                self.move_target_m = None  # arrived

        # Off-leash dog chases the animal.
        if w.dog_pos is not None and w.animal_state != "left_scene":
            d = w.animal_pos - w.dog_pos
            step = max(-self.params["dog_speed_m_s"] * dt, min(self.params["dog_speed_m_s"] * dt, d))
            # Dog stops just short of contact and harasses from there.
            if abs(d) > self.params["dog_standoff_m"]:
                w.dog_pos += step


class Bystanders:
    """Copycat crowd: grows while the visitor is inside the buffer and the animal
    is visibly reacting; disperses when the animal leaves."""

    def __init__(self, species: SpeciesProfile, params: dict, rng: Random):
        self.species = species
        self.params = params
        self.rng = rng
        self.milestones_hit: set[int] = set()

    def update(self, w: World, dt: float) -> None:
        buffer_m = self.species.rule_for(w.has_pup).min_distance_m
        if w.animal_state == "left_scene":
            leavers = sum(1 for _ in range(w.crowd) if self.rng.random() < self.params["crowd_disperse_p"])
            if leavers:
                w.crowd = max(0, w.crowd - leavers)
                if w.crowd == 0 and "dispersed" not in self.milestones_hit:
                    self.milestones_hit.add(-1)
                    w.emit("crowd", "bystanders", "With the animal gone, the onlookers drift away.")
            return
        if w.visitor_distance < buffer_m and w.animal_state not in ("resting", "left_scene"):
            p = min(0.5, self.params["crowd_join_p_base"] + self.params["crowd_join_p_per_person"] * w.crowd)
            if w.crowd < self.params["crowd_cap"] and self.rng.random() < p:
                w.crowd += 1
                for milestone in self.params["crowd_milestones"]:
                    if w.crowd == milestone and milestone not in self.milestones_hit:
                        self.milestones_hit.add(milestone)
                        w.emit("crowd", "bystanders",
                               f"A crowd of {milestone} onlookers has gathered behind the {self.species.visitor_noun}, phones out.")


class Ranger:
    """Chance of a report rises with crowd size; arrives after a delay."""

    def __init__(self, species: SpeciesProfile, params: dict, rng: Random):
        self.species = species
        self.params = params
        self.rng = rng

    def update(self, w: World, dt: float) -> None:
        if not w.ranger_reported and w.crowd > 0:
            p = self.params["report_p_per_tick_per_person"] * w.crowd
            if self.rng.random() < p:
                w.ranger_reported = True
                w.ranger_report_t = w.t
                w.emit("ranger", "bystanders", "Someone in the crowd phones in a report about the disturbance.")
        if w.ranger_reported and not w.ranger_arrived:
            if w.t - w.ranger_report_t >= self.params["ranger_delay_s"]:
                w.ranger_arrived = True
                w.emit("ranger", "ranger", "A uniformed ranger arrives at the edge of the scene and moves people back.")


class Animal:
    """Stress 0..1 driving resting -> alert -> moving_away -> fleeing, or
    defensive when it has a pup and a threat is under 5 m."""

    def __init__(self, species: SpeciesProfile, params: dict, rng: Random):
        self.species = species
        self.params = params
        self.rng = rng
        self.reacted = False
        self.defensive_s = 0.0  # time spent defending a pup at close range

    def update(self, w: World, dt: float, visitor_spike: float) -> None:
        if w.animal_state == "left_scene":
            return
        p = self.params
        buffer_m = self.species.rule_for(w.has_pup).min_distance_m

        pressure = 0.0
        if w.visitor_distance < buffer_m:
            pressure += p["stress_rate_proximity"] * (1.0 - w.visitor_distance / buffer_m)
        dd = w.dog_distance
        if dd is not None and dd < buffer_m:
            pressure += p["stress_rate_dog"] * (1.0 - dd / buffer_m)
        if w.crowd > 0 and w.visitor_distance < 2 * buffer_m:
            pressure += p["stress_rate_crowd"] * min(w.crowd, 10) / 10.0
        # Aerial and acoustic stressors are not stopped by the ground buffer.
        if w.drone_airborne:
            pressure += p["stress_rate_drone"]
        if w.noise_on and w.visitor_distance < p["noise_range_buffers"] * buffer_m:
            pressure += p["stress_rate_noise"]

        if w.has_pup:
            pressure *= p["pup_stress_multiplier"]
            visitor_spike *= p["pup_stress_multiplier"]

        if pressure == 0.0 and visitor_spike == 0.0:
            w.stress = max(0.0, w.stress * math.exp(-p["stress_decay_per_s"] * dt))
        else:
            w.stress = min(1.0, w.stress + pressure * dt + visitor_spike)

        threat_d = min(w.visitor_distance, dd if dd is not None else float("inf"))
        prev = w.animal_state
        if prev == "fleeing":
            new = "fleeing"  # no turning back mid-flight
        elif w.has_pup:
            # A mother will not leave the pup: she holds ground (alert, then
            # defensive when the threat is under 5 m) and only bolts after
            # defending at close range for a sustained stretch.
            if threat_d < p["defensive_threat_m"] and w.stress >= p["alert_threshold"]:
                self.defensive_s += dt
                new = "fleeing" if self.defensive_s >= p["pup_defend_bolt_s"] else "defensive"
            elif w.stress >= p["alert_threshold"]:
                new = "alert"
            else:
                new = "resting"
        elif w.stress >= p["flee_threshold"]:
            new = "fleeing"
        elif w.stress >= p["move_away_threshold"]:
            new = "moving_away"
        elif w.stress >= p["alert_threshold"]:
            new = "alert"
        else:
            new = prev if prev in ("alert",) and w.stress > p["alert_threshold"] * 0.5 else "resting"

        if new != prev:
            w.animal_state = new
            self.reacted = self.reacted or new != "resting"
            visuals = self.species.behavior_visuals
            if new == "fleeing" and w.has_pup:
                w.emit("behavior", "animal",
                       f"The mother {self.species.animal_noun} bolts for {self.species.retreat_destination}, leaving the pup alone on the sand.")
            else:
                w.emit("behavior", "animal", f"The {self.species.animal_noun} {visuals[new]}.")

        # Movement when disturbed: retreat in the positive direction.
        speed = self.species.animal_speed_m_s.get(w.animal_state)
        if speed:
            w.animal_pos += speed * dt
            if w.animal_pos >= self.species.leave_scene_distance_m and w.animal_state == "fleeing":
                w.animal_state = "left_scene"
                w.emit("behavior", "animal",
                       f"The {self.species.animal_noun} {self.species.behavior_visuals['left_scene']}.")
