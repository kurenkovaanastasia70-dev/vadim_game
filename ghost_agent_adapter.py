"""Connect ghost state rules to the game's sensors and effects."""

import random

import pygame

from autonomous_agents import AgentContext, AgentRuntime, Observation

from ghost_agent_policy import ghost_policy


def update_ghost_state(ghost, player_rect, debug_mode=False):
    previous_state = ghost.state
    ghost.state_timer += 1
    current_room = ghost.get_current_room_id()
    distance = ghost.get_distance_to_player(player_rect)
    same_room = ghost.is_same_room_as_player(player_rect)

    if ghost.is_playing_spawn:
        now = pygame.time.get_ticks()
        if now - ghost.spawn_animation_timer >= ghost.spawn_animation_speed:
            ghost.spawn_animation_timer = now
            ghost.spawn_animation_frame += 1
            if ghost.spawn_animation_frame >= len(ghost.spawn_animation):
                ghost.is_playing_spawn = False
                ghost.spawn_animation_frame = 0
                if ghost.sprite:
                    ghost.sprite.set_alpha(ghost.base_alpha)
        return

    if ghost.is_frozen_after_appear:
        ghost.appear_freeze_timer += 1
        if ghost.appear_freeze_timer >= ghost.appear_freeze_duration:
            ghost.is_frozen_after_appear = False
            ghost.appear_freeze_timer = 0
        return

    facts = {"same_room": same_room}
    if previous_state.value == "invisible":
        appear_time = ghost.initial_appear_time if ghost.is_first_appearance else ghost.invisibility_duration
        facts["appearance_due"] = ghost.state_timer >= appear_time
    else:
        ghost.invisibility_timer += 1
        facts["invisibility_due"] = ghost.invisibility_timer >= ghost.time_until_invisible

    if (previous_state.value == "patrol" and not same_room
            and not facts["invisibility_due"]
            and ghost.state_timer >= ghost.patrol_duration):
        facts["patrol_to_wander"] = random.random() < 0.3
    if previous_state.value == "return":
        facts["home_reached"] = current_room == ghost.home_room_id

    context = AgentContext(previous_state.value, ghost.state_timer - 1)
    if not hasattr(ghost, "agent_runtime"):
        ghost.agent_runtime = AgentRuntime(
            ghost_policy(idle_duration=ghost.idle_duration, patrol_duration=ghost.patrol_duration),
            context, agent_id="ghost",
        )
    else:
        ghost.agent_runtime.context = context
    result = ghost.agent_runtime.step(Observation(
        facts=facts, values={"distance_to_player": distance},
    ))
    ghost.state = type(previous_state)(result.context.state)
    ghost.state_timer = result.context.steps_in_state
    reason = result.decision.reason

    if reason == "invisibility_due":
        ghost.invisibility_duration = random.randint(*ghost.invisible_duration_range)
        if ghost.sprite:
            ghost.sprite.set_alpha(0)
    elif reason == "appearance_due":
        ghost.invisibility_timer = 0
        ghost.time_until_invisible = random.randint(30 * 60, 60 * 60)
        ghost.is_frozen_after_appear = True
        ghost.appear_freeze_timer = 0
        if ghost.is_first_appearance:
            ghost.is_first_appearance = False
            ghost.invisibility_duration = random.randint(*ghost.invisible_duration_range)
            if ghost.spawn_animation:
                ghost.is_playing_spawn = True
                ghost.spawn_animation_frame = 0
                ghost.spawn_animation_timer = pygame.time.get_ticks()
        if not ghost.is_playing_spawn and ghost.sprite:
            ghost.sprite.set_alpha(ghost.base_alpha)
        return

    if reason == "wander_timeout":
        new_home = ghost.get_current_room_id()
        if new_home != -1 and random.random() < 0.6:
            ghost.home_room_id = new_home
            ghost._generate_smart_patrol_points()
    elif reason in ("target_too_far", "search_timeout", "return_timeout"):
        new_home = ghost.get_current_room_id()
        if new_home != -1:
            ghost.home_room_id = new_home
            ghost._generate_smart_patrol_points()

    if debug_mode and ghost.state_timer % 180 == 0:
        player_room = ghost.get_player_room_id(player_rect)
        print(f"[FSM Debug] State={ghost.state.value}, GhostRoom={current_room}, "
              f"HomeRoom={ghost.home_room_id}, PlayerRoom={player_room}, "
              f"SameRoom={same_room}, Distance={distance:.1f}px, Timer={ghost.state_timer}")
    if debug_mode and ghost.state != previous_state:
        print(f"[FSM] {previous_state.value} -> {ghost.state.value}: {reason}")
