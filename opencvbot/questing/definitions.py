"""Clean-room sequential quest definitions.

The step data below is a clean-room encoding of the public OSRS Wiki quest
walkthroughs (dialogue option numbers, target names, item names and world
coordinates).  No upstream quest-bot code or assets are copied.  Each quest is
an ordered tuple of :class:`QuestStep` entries executed by
:class:`opencvbot.questing.engine.QuestEngine`; independent completion
predicates (``item:``, ``pos:``, ``plane:``, ``dialogue``, ``reward`` ...) let
the engine resume safely and skip steps that are already satisfied.
"""

from __future__ import annotations

from opencvbot.questing.engine import (
    QuestDefinition,
    QuestStep,
    StepKind,
    step,
)


def _talk(
    step_id: str,
    npc: str,
    world: tuple[int, int, int],
    *,
    options: tuple[int, ...] = (1,),
    after_options: tuple[int, ...] | None = None,
    verify: str = "dialogue",
    tolerance: float = 4.0,
    conversation_verify: str = "",
    timeout: float = 12.0,
    max_clicks: int = 24,
    note: str = "",
) -> tuple[QuestStep, ...]:
    """A Talk-to click followed by a mouse-driven dialogue conversation."""
    talk = step(
        f"{step_id}_talk",
        StepKind.TALK,
        target=npc,
        action="Talk-to",
        world=world,
        tolerance=tolerance,
        timeout=timeout,
        verify=verify,
        note=note,
    )
    answers = after_options if after_options is not None else options
    converse = step(
        f"{step_id}_dialogue",
        StepKind.CONVERSATION,
        target=npc,
        options=answers,
        timeout=max(25.0, timeout * 2.0),
        max_clicks=max_clicks,
        # A finished conversation closes the dialogue modal.  This also lets
        # the engine skip the conversation when it is already ahead (no modal
        # open), while an item predicate verifies the actual reward.
        verify=conversation_verify or "not_dialogue",
        note=note,
    )
    return (talk, converse)


def _walk(
    step_id: str,
    world: tuple[int, int, int],
    *,
    tolerance: float = 2.5,
    timeout: float = 90.0,
    verify: str = "",
    note: str = "",
) -> QuestStep:
    if not verify:
        # Position predicates double as ahead-detection: if the player is
        # already within tolerance of the walk target, the walk is skipped.
        verify = f"pos:{world[0]},{world[1]},{world[2]},{max(1.0, float(tolerance))}"
    return step(
        step_id,
        StepKind.WALK,
        world=world,
        tolerance=tolerance,
        timeout=timeout,
        verify=verify,
        note=note,
    )


def _door(
    step_id: str,
    world: tuple[int, int, int],
    *,
    target: str = "Door",
    action: str = "Open",
    tolerance: float = 2.5,
    timeout: float = 15.0,
    verify: str = "",
    note: str = "",
) -> QuestStep:
    # Door Open clicks are acknowledgement-based: opening/clicking a door in
    # OSRS can immediately walk the character through and auto-close it behind
    # them, so waiting for a persistent "Close" object state makes the bot
    # bounce through the door back and forth.  The following WALK step verifies
    # actual arrival at the next destination instead.
    return step(
        step_id,
        StepKind.INTERACT_OBJECT,
        target=target,
        action=action,
        world=world,
        tolerance=tolerance,
        timeout=timeout,
        verify=verify,
        note=note,
    )


# ---------------------------------------------------------------------------
# Tutorial Island (classic Gielinor Guide -> Magic Instructor progression)
# ---------------------------------------------------------------------------

_TUTORIAL_STEPS: list[QuestStep] = []


def _tutorial_talk(
    step_id: str,
    npc: str,
    world: tuple[int, int, int],
    *,
    options: tuple[int, ...] = (1, 1, 1),
    conversation_verify: str = "",
    tolerance: float = 4.0,
    note: str = "",
) -> None:
    _TUTORIAL_STEPS.extend(
        _talk(
            step_id,
            npc,
            world,
            options=options,
            tolerance=tolerance,
            conversation_verify=conversation_verify,
            note=note,
        )
    )


_tutorial_talk(
    "gielinor_guide",
    "Gielinor Guide",
    (3094, 3107, 0),
    note="Starting house: accept the welcome, experience and settings chat.",
)
_TUTORIAL_STEPS.append(
    # Starting-house door measured live from Target Lens at (3098, 3107).
    _door("leave_starting_house", (3098, 3107, 0), tolerance=5.0)
)
_TUTORIAL_STEPS.append(_walk("walk_survival", (3103, 3095, 0), tolerance=3.0))
_tutorial_talk("survival_expert_net", "Survival Expert", (3103, 3095, 0))
_TUTORIAL_STEPS.append(
    step(
        "fish_shrimps",
        StepKind.INTERACT_NPC,
        target="Fishing spot",
        action="Net",
        world=(3101, 3092, 0),
        tolerance=4.0,
        timeout=15.0,
        max_attempts=6,
        verify="item:raw shrimps",
    )
)
_tutorial_talk(
    "survival_expert_axe",
    "Survival Expert",
    (3103, 3095, 0),
    conversation_verify="item:tinderbox",
)
_TUTORIAL_STEPS.append(
    step(
        "chop_tree",
        StepKind.INTERACT_OBJECT,
        target="Tree",
        action="Chop down",
        world=(3095, 3092, 0),
        tolerance=7.0,
        timeout=20.0,
        max_attempts=6,
        verify="item:logs",
    )
)
_TUTORIAL_STEPS.append(
    step(
        "light_fire",
        StepKind.COMBINE,
        item="tinderbox",
        item2="logs",
        timeout=8.0,
        max_attempts=4,
        verify="not_item:logs",
        note="Select tinderbox then click logs in the inventory.",
    )
)
_TUTORIAL_STEPS.append(
    step("wait_fire", StepKind.WAIT, timeout=1.2, verify="not_item:logs")
)
_TUTORIAL_STEPS.append(
    step(
        "cook_shrimps",
        StepKind.USE_ON_OBJECT,
        target="Fire",
        item="raw shrimps",
        world=(3095, 3092, 0),
        tolerance=6.0,
        timeout=12.0,
        max_attempts=6,
        verify="not_item:raw shrimps",
    )
)
_TUTORIAL_STEPS.append(_walk("walk_chef", (3075, 3085, 0), tolerance=3.0))
_tutorial_talk(
    "master_chef_dough",
    "Master Chef",
    (3075, 3085, 0),
    conversation_verify="item:pot of flour",
)
_TUTORIAL_STEPS.append(
    step(
        "make_bread_dough",
        StepKind.COMBINE,
        item="pot of flour",
        item2="bucket of water",
        timeout=8.0,
        max_attempts=4,
        verify="item:bread dough",
    )
)
_TUTORIAL_STEPS.append(
    step(
        "bake_bread",
        StepKind.USE_ON_OBJECT,
        target="Cooking range",
        item="bread dough",
        world=(3074, 3082, 0),
        tolerance=4.0,
        timeout=12.0,
        max_attempts=6,
        verify="item:bread",
    )
)
_TUTORIAL_STEPS.append(_walk("walk_quest_guide", (3086, 3122, 0), tolerance=3.0))
_tutorial_talk(
    "quest_guide",
    "Quest Guide",
    (3086, 3122, 0),
    options=(1, 1, 1, 1, 1),
    note="Quest journal explanation; choices only continue the conversation.",
)

# The mine and combat areas are underground; a ladder/trapdoor near the
# island centre leads down to the Mining Instructor.  The engine walks to the
# supplied world point before looking for the ladder object in the live feed.
_TUTORIAL_STEPS.extend(
    (
        step(
            "climb_down_to_mine",
            StepKind.INTERACT_OBJECT,
            target="Ladder",
            action="Climb-down",
            world=(3111, 3125, 0),
            tolerance=4.0,
            timeout=25.0,
            max_attempts=6,
            verify="pos:3111,9530,0,8",
            optional=True,
            note="Tutorial Island ladder to the mining/combat caves.",
        ),
        _walk("walk_mining_instructor", (3081, 9504, 0), tolerance=4.0),
        *_talk(
            "mining_instructor_pickaxe",
            "Mining Instructor",
            (3081, 9504, 0),
            options=(1, 1),
            conversation_verify="item:bronze pickaxe",
        ),
        step(
            "mine_copper",
            StepKind.INTERACT_OBJECT,
            target="Copper rock",
            action="Mine",
            world=(3084, 9507, 0),
            tolerance=5.0,
            timeout=18.0,
            max_attempts=7,
            verify="item:copper ore",
        ),
        step(
            "mine_tin",
            StepKind.INTERACT_OBJECT,
            target="Tin rock",
            action="Mine",
            world=(3087, 9508, 0),
            tolerance=5.0,
            timeout=18.0,
            max_attempts=7,
            verify="item:tin ore",
        ),
        step(
            "smelt_bronze",
            StepKind.USE_ON_OBJECT,
            target="Furnace",
            item="copper ore",
            world=(3089, 9505, 0),
            tolerance=4.0,
            timeout=15.0,
            max_attempts=5,
            verify="item:bronze bar",
            note="Use copper on furnace; the tin ore and copper ore combine into a bronze bar.",
        ),
        step(
            "smith_bronze_dagger",
            StepKind.USE_ON_OBJECT,
            target="Anvil",
            item="bronze bar",
            world=(3087, 9501, 0),
            tolerance=4.0,
            timeout=15.0,
            max_attempts=5,
            verify="item:bronze dagger",
        ),
        *_talk(
            "mining_instructor_done",
            "Mining Instructor",
            (3081, 9504, 0),
            options=(1,),
        ),
        _walk("walk_combat_instructor", (3105, 9508, 0), tolerance=3.0),
        *_talk(
            "combat_instructor_melee",
            "Combat Instructor",
            (3105, 9508, 0),
            options=(1,),
        ),
        step(
            "wield_dagger",
            StepKind.CLICK_ITEM,
            item="bronze dagger",
            timeout=6.0,
            max_attempts=3,
            note="Clicking the dagger in the inventory wields it.",
        ),
        step(
            "kill_rat_melee",
            StepKind.INTERACT_NPC,
            target="Giant rat",
            action="Attack",
            world=(3107, 9512, 0),
            tolerance=6.0,
            timeout=30.0,
            max_attempts=8,
            verify="",
            note="Attack one giant rat until it dies; the instructor advances the tutorial.",
        ),
        *_talk(
            "combat_instructor_ranged",
            "Combat Instructor",
            (3105, 9508, 0),
            options=(1,),
            conversation_verify="item:shortbow",
        ),
        step(
            "kill_rat_ranged",
            StepKind.INTERACT_NPC,
            target="Giant rat",
            action="Attack",
            world=(3107, 9512, 0),
            tolerance=6.0,
            timeout=30.0,
            max_attempts=8,
            note="Ranged tutorial rat; the shortbow and arrows are equipped automatically.",
        ),
        *_talk(
            "combat_instructor_done",
            "Combat Instructor",
            (3105, 9508, 0),
            options=(1,),
        ),
        step(
            "climb_up_from_mine",
            StepKind.INTERACT_OBJECT,
            target="Ladder",
            action="Climb-up",
            world=(3111, 9530, 0),
            tolerance=5.0,
            timeout=25.0,
            max_attempts=6,
            optional=True,
            # Underground Tutorial Island is still plane 0; verify the actual
            # overworld tile next to the bank ladder instead of plane:0.
            verify="pos:3111,3125,0,6",
        ),
        _walk("walk_account_guide", (3128, 3125, 0), tolerance=3.0),
        *_talk(
            "account_guide",
            "Account Guide",
            (3128, 3125, 0),
            options=(1, 1, 1),
        ),
        step(
            "open_bank_booth",
            StepKind.INTERACT_OBJECT,
            target="Bank booth",
            action="Use",
            world=(3127, 3124, 0),
            tolerance=4.0,
            timeout=15.0,
            max_attempts=5,
            note="The bank tutorial opens the first bank interface.",
        ),
        step("wait_bank", StepKind.WAIT, timeout=1.5),
        step(
            "use_poll_booth",
            StepKind.INTERACT_OBJECT,
            target="Poll booth",
            action="Use",
            world=(3126, 3122, 0),
            tolerance=4.0,
            timeout=15.0,
            max_attempts=5,
        ),
        _walk("walk_chapel", (3125, 3106, 0), tolerance=3.0),
        *_talk(
            "brother_brace",
            "Brother Brace",
            (3125, 3106, 0),
            options=(1, 1, 1),
        ),
        step(
            "open_prayer_list",
            StepKind.CUSTOM,
            target="tutorial_open_prayer",
            timeout=6.0,
            max_attempts=3,
            note="Clicks the Prayer tab/button by mouse (no keybind).",
        ),
        step("wait_prayer", StepKind.WAIT, timeout=1.0),
        _walk("walk_magic_instructor", (3141, 3087, 0), tolerance=3.0),
        *_talk(
            "magic_instructor_runes",
            "Magic Instructor",
            (3141, 3087, 0),
            options=(1, 1),
            conversation_verify="item:air rune",
        ),
        step(
            "cast_wind_strike",
            StepKind.CUSTOM,
            target="tutorial_cast_wind_strike",
            world=(3140, 3094, 0),
            tolerance=6.0,
            timeout=25.0,
            max_attempts=6,
            note="Selects Wind Strike from the spellbook and clicks a chicken.",
        ),
        *_talk(
            "magic_instructor_leave",
            "Magic Instructor",
            (3141, 3087, 0),
            options=(1, 1),
            note="Final tutorial conversation; the instructor directs the player to Home Teleport.",
        ),
    )
)


TUTORIAL_ISLAND = QuestDefinition(
    id="tutorial_island",
    name="Tutorial Island",
    description=(
        "Classic Tutorial Island progression from the Gielinor Guide through the "
        "Survival Expert, Master Chef, Quest Guide, Mining/Smithing, Combat, "
        "Bank/Account Guide, Chapel and Magic Instructor. Ground-floor/dungeon "
        "coordinates follow the OSRS Wiki/classic island layout; if OSRS has "
        "instanced or renamed a tutorial NPC the step log names the missing "
        "target so it can be adjusted."
    ),
    steps=tuple(_TUTORIAL_STEPS),
    quest_points=0,
    final_verify="reward",
    source="OSRS Wiki Tutorial Island (clean-room step encoding)",
)


# ---------------------------------------------------------------------------
# Romeo & Juliet
# ---------------------------------------------------------------------------

ROMEO_AND_JULIET = QuestDefinition(
    id="romeo_and_juliet",
    name="Romeo & Juliet",
    description=(
        "Talk to Romeo in Varrock Square, visit Juliet on the upper floor of the "
        "Leptoc mansion west of Varrock west bank, deliver her message, consult "
        "Father Lawrence, pick cadava berries and get the potion from the "
        "Apothecary, give it to Juliet, then tell Romeo to meet her in the crypt."
    ),
    steps=(
        *_talk(
            "start_romeo",
            "Romeo",
            (3211, 3425, 0),
            options=(1, 1),
            tolerance=5.0,
            note="Romeo can wander into the general store just south of the square.",
        ),
        _walk("walk_leptoc_mansion", (3160, 3442, 0), tolerance=3.0),
        _door("enter_leptoc_mansion", (3159, 3442, 0), tolerance=3.0),
        step(
            "climb_leptoc_stairs",
            StepKind.INTERACT_OBJECT,
            target="Staircase",
            action="Climb-up",
            world=(3157, 3435, 0),
            tolerance=3.0,
            timeout=18.0,
            max_attempts=6,
            verify="plane:1",
        ),
        _walk("walk_juliet_balcony", (3158, 3426, 1), tolerance=3.0, timeout=45.0),
        *_talk(
            "juliet_message",
            "Juliet",
            (3158, 3426, 1),
            options=(1, 1),
            tolerance=4.0,
            conversation_verify="item:message",
            note="Juliet gives the message; a prior Recipe for Disaster account may differ.",
        ),
        _walk("walk_leptoc_stairs_down", (3156, 3435, 1), tolerance=3.0, timeout=45.0),
        step(
            "climb_down_leptoc_stairs",
            StepKind.INTERACT_OBJECT,
            target="Staircase",
            action="Climb-down",
            world=(3156, 3435, 1),
            tolerance=3.0,
            timeout=18.0,
            max_attempts=6,
            verify="plane:0",
        ),
        _walk("walk_romeo_with_message", (3211, 3425, 0), tolerance=5.0),
        *_talk(
            "deliver_message_romeo",
            "Romeo",
            (3211, 3425, 0),
            options=(4,),
            tolerance=5.0,
            conversation_verify="not_item:message",
        ),
        _walk("walk_father_lawrence", (3254, 3485, 0), tolerance=4.0),
        *_talk(
            "father_lawrence",
            "Father Lawrence",
            (3254, 3485, 0),
            options=(1, 1, 1),
            tolerance=5.0,
            note="Father Lawrence explains the fake-death potion plan.",
        ),
        _walk("walk_cadava_bushes", (3271, 3367, 0), tolerance=3.0),
        step(
            "pick_cadava_berries",
            StepKind.INTERACT_OBJECT,
            target="Cadava bush",
            action="Pick-from",
            world=(3271, 3367, 0),
            tolerance=3.0,
            timeout=18.0,
            max_attempts=6,
            verify="item:cadava berries",
            note="Bushes at (3264,3366), (3271,3367), (3268,3370), (3277,3374); south-west bush is always empty.",
        ),
        _walk("walk_apothecary", (3195, 3404, 0), tolerance=4.0),
        *_talk(
            "apothecary_potion",
            "Apothecary",
            (3195, 3404, 0),
            options=(2, 1),
            tolerance=4.0,
            conversation_verify="item:cadava potion",
            note="Option 2 then 1 matches the wiki default; Ratcatchers/A Tail of Two Cats accounts may use option 2/3 for the first reply.",
        ),
        _walk("walk_leptoc_again", (3160, 3442, 0), tolerance=3.0),
        _door("enter_leptoc_again", (3159, 3442, 0), tolerance=3.0),
        step(
            "climb_leptoc_stairs_again",
            StepKind.INTERACT_OBJECT,
            target="Staircase",
            action="Climb-up",
            world=(3157, 3435, 0),
            tolerance=3.0,
            timeout=18.0,
            max_attempts=6,
            verify="plane:1",
        ),
        _walk("walk_juliet_again", (3158, 3426, 1), tolerance=3.0, timeout=45.0),
        step(
            "give_potion_juliet",
            StepKind.USE_ON_NPC,
            item="cadava potion",
            target="Juliet",
            action="Talk-to",
            world=(3158, 3426, 1),
            tolerance=4.0,
            timeout=15.0,
            max_attempts=6,
            verify="not_item:cadava potion",
        ),
        step(
            "juliet_cutscene",
            StepKind.CUTSCENE,
            timeout=25.0,
            max_clicks=18,
            note="Click through Juliet's fake-death cutscene with mouse clicks.",
        ),
        _walk("walk_leptoc_exit", (3156, 3435, 1), tolerance=3.0, timeout=45.0),
        step(
            "climb_down_leptoc_final",
            StepKind.INTERACT_OBJECT,
            target="Staircase",
            action="Climb-down",
            world=(3156, 3435, 1),
            tolerance=3.0,
            timeout=18.0,
            max_attempts=6,
            verify="plane:0",
        ),
        _door("exit_leptoc_mansion", (3159, 3442, 0), tolerance=3.0),
        _walk("walk_romeo_final", (3211, 3425, 0), tolerance=5.0),
        *_talk(
            "romeo_final",
            "Romeo",
            (3211, 3425, 0),
            options=(1, 1),
            tolerance=5.0,
            note="Tell Romeo to meet Juliet in the crypt.",
        ),
    ),
    quest_points=5,
    final_verify="reward",
    source="OSRS Wiki Romeo & Juliet quick guide (clean-room step encoding)",
)


# ---------------------------------------------------------------------------
# Ernest the Chicken
# ---------------------------------------------------------------------------

_ERNEST_LEVER_DOWN = {
    "a": (3108, 9745, 0),
    "b": (3118, 9752, 0),
    "c": (3112, 9760, 0),
    "d": (3108, 9767, 0),
    "e": (3097, 9767, 0),
    "f": (3096, 9765, 0),
}


def _lever(step_id: str, name: str) -> QuestStep:
    world = _ERNEST_LEVER_DOWN[name.lower()]
    return step(
        step_id,
        StepKind.INTERACT_OBJECT,
        target="Lever",
        action="Pull",
        world=world,
        tolerance=2.5,
        timeout=18.0,
        max_attempts=6,
        note=f"Pull lever {name.upper()} at {world[0]},{world[1]}.",
    )


def _basement_walk(step_id: str, world: tuple[int, int, int]) -> QuestStep:
    return _walk(step_id, world, tolerance=2.5, timeout=30.0)


_ERNEST_STEPS: list[QuestStep] = []


def _ernest_add(*items: QuestStep) -> None:
    _ERNEST_STEPS.extend(items)


_ernest_add(
    *_talk(
        "veronica_start",
        "Veronica",
        (3110, 3330, 0),
        options=(1,),
        tolerance=4.0,
        note="Accept the quest outside the Draynor Manor gate.",
    ),
    _walk("walk_manor_front", (3108, 3352, 0), tolerance=3.0),
    _door("enter_manor", (3108, 3353, 0), tolerance=3.0, target="Door"),
    _walk("walk_main_staircase_up", (3109, 3364, 0), tolerance=2.5),
    step(
        "climb_manor_stairs_1",
        StepKind.INTERACT_OBJECT,
        target="Staircase",
        action="Climb-up",
        world=(3109, 3364, 0),
        tolerance=2.5,
        timeout=18.0,
        max_attempts=6,
        verify="plane:1",
    ),
    _walk("walk_fish_food", (3108, 3356, 1), tolerance=2.5, timeout=35.0),
    step(
        "pick_fish_food",
        StepKind.LOOT,
        target="Fish food",
        world=(3109, 3357, 1),
        tolerance=3.0,
        timeout=15.0,
        max_attempts=6,
        verify="item:fish food",
    ),
    _walk("walk_stairs_down_1", (3109, 3365, 1), tolerance=2.5, timeout=35.0),
    step(
        "climb_manor_stairs_down_1",
        StepKind.INTERACT_OBJECT,
        target="Staircase",
        action="Climb-down",
        world=(3109, 3365, 1),
        tolerance=2.5,
        timeout=18.0,
        max_attempts=6,
        verify="plane:0",
    ),
    _walk("walk_poison_room", (3097, 3366, 0), tolerance=3.0, timeout=40.0),
    step(
        "pick_poison",
        StepKind.LOOT,
        target="Poison",
        world=(3097, 3366, 0),
        tolerance=3.0,
        timeout=15.0,
        max_attempts=6,
        verify="item:poison",
    ),
    step(
        "make_poisoned_fish_food",
        StepKind.COMBINE,
        item="poison",
        item2="fish food",
        timeout=8.0,
        max_attempts=4,
        verify="item:poisoned fish food",
    ),
    _walk("walk_bookcase_room", (3100, 3358, 0), tolerance=3.0, timeout=40.0),
    step(
        "search_bookcase",
        StepKind.INTERACT_OBJECT,
        target="Bookcase",
        action="Search",
        world=(3097, 3358, 0),
        tolerance=3.0,
        timeout=18.0,
        max_attempts=6,
        note="Opens the secret room behind the west bookcase.",
    ),
    _walk("walk_secret_room", (3094, 3360, 0), tolerance=2.5, timeout=25.0),
    step(
        "climb_down_basement_ladder",
        StepKind.INTERACT_OBJECT,
        target="Ladder",
        action="Climb-down",
        world=(3092, 3362, 0),
        tolerance=3.0,
        timeout=20.0,
        max_attempts=6,
        verify="pos:3117,9754,0,7",
        note="Ladder in the Draynor Manor secret room leads to the basement maze.",
    ),
    # Lever puzzle (wiki order): B, A down -> door 1 -> D down -> back ->
    # B, A up -> doors 3,4,5 -> E,F down -> doors 6,7 -> C down ->
    # back through 7,6 -> E up -> doors 6,8,3 -> door 9 -> oil can.
    _lever("lever_b_down", "B"),
    _lever("lever_a_down", "A"),
    _door("open_door_1", (3108, 9758, 0), tolerance=2.0),
    _basement_walk("step_to_door_1", (3108, 9758, 0)),
    _basement_walk("enter_room_cd", (3108, 9762, 0)),
    _lever("lever_d_down", "D"),
    _basement_walk("return_to_door_1", (3108, 9758, 0)),
    _door("back_through_door_1", (3108, 9758, 0), tolerance=2.0),
    _basement_walk("return_to_entrance", (3108, 9752, 0)),
    _lever("lever_b_up", "B"),
    _lever("lever_a_up", "A"),
    _door("open_door_3", (3102, 9758, 0), tolerance=2.0),
    _basement_walk("enter_room_2_south", (3102, 9760, 0)),
    _door("open_door_4", (3099, 9760, 0), tolerance=2.0),
    _basement_walk("enter_room_4_south", (3096, 9760, 0)),
    _door("open_door_5", (3096, 9763, 0), tolerance=2.0),
    _basement_walk("enter_room_with_e_f", (3096, 9765, 0)),
    _lever("lever_e_down", "E"),
    _lever("lever_f_down", "F"),
    _door("open_door_6", (3100, 9765, 0), tolerance=2.0),
    _basement_walk("enter_room_6_north", (3102, 9765, 0)),
    _door("open_door_7", (3105, 9765, 0), tolerance=2.0),
    _basement_walk("enter_room_cd_from_7", (3108, 9762, 0)),
    _lever("lever_c_down", "C"),
    _door("return_door_7", (3105, 9765, 0), tolerance=2.0),
    _basement_walk("return_to_room_7", (3102, 9765, 0)),
    _door("return_door_6", (3100, 9765, 0), tolerance=2.0),
    _basement_walk("return_to_e_f_room", (3096, 9765, 0)),
    _lever("lever_e_up", "E"),
    _door("exit_door_6", (3100, 9765, 0), tolerance=2.0),
    _basement_walk("go_to_room_8_side", (3102, 9765, 0)),
    _door("open_door_8", (3102, 9762, 0), tolerance=2.0),
    _basement_walk("go_to_room_3_side", (3102, 9760, 0)),
    _door("open_door_3_return", (3102, 9758, 0), tolerance=2.0),
    _basement_walk("return_to_main_room", (3108, 9752, 0)),
    _door("open_door_9", (3100, 9755, 0), tolerance=2.0),
    _basement_walk("enter_oil_can_room", (3094, 9755, 0)),
    step(
        "pick_oil_can",
        StepKind.LOOT,
        target="Oil can",
        world=(3092, 9755, 0),
        tolerance=3.0,
        timeout=15.0,
        max_attempts=6,
        verify="item:oil can",
    ),
    _basement_walk("walk_back_to_ladder", (3116, 9754, 0)),
    step(
        "climb_up_basement_ladder",
        StepKind.INTERACT_OBJECT,
        target="Ladder",
        action="Climb-up",
        world=(3117, 9754, 0),
        tolerance=3.0,
        timeout=20.0,
        max_attempts=6,
    ),
    _walk("walk_secret_lever", (3097, 3358, 0), tolerance=3.0, timeout=30.0),
    step(
        "pull_secret_room_lever",
        StepKind.INTERACT_OBJECT,
        target="Lever",
        action="Pull",
        world=(3096, 3357, 0),
        tolerance=3.0,
        timeout=15.0,
        max_attempts=6,
        note="Pulls the surface lever to reopen the bookcase secret door.",
    ),
    _walk("walk_spade_room", (3120, 3359, 0), tolerance=3.0, timeout=40.0),
    step(
        "pick_spade",
        StepKind.LOOT,
        target="Spade",
        world=(3120, 3359, 0),
        tolerance=3.0,
        timeout=15.0,
        max_attempts=6,
        verify="item:spade",
    ),
    _walk("walk_back_exit_inside", (3123, 3358, 0), tolerance=2.5, timeout=25.0),
    _door("open_manor_back_door", (3126, 3358, 0), tolerance=3.0),
    _walk("walk_outside_back", (3130, 3358, 0), tolerance=3.0, timeout=30.0),
    _walk("walk_around_manor", (3086, 3364, 0), tolerance=3.0, timeout=60.0),
    step(
        "search_compost_heap",
        StepKind.INTERACT_OBJECT,
        target="Compost heap",
        action="Search",
        world=(3085, 3361, 0),
        tolerance=3.0,
        timeout=18.0,
        max_attempts=6,
        verify="item:key",
        note="Requires the spade; gives the key used for the rubber tube room.",
    ),
    _walk("walk_fountain", (3088, 3335, 0), tolerance=3.0, timeout=45.0),
    step(
        "use_poisoned_fish_on_fountain",
        StepKind.USE_ON_OBJECT,
        target="Fountain",
        item="poisoned fish food",
        world=(3088, 3335, 0),
        tolerance=3.0,
        timeout=15.0,
        max_attempts=6,
        note="Kills the piranhas in the south-west fountain.",
    ),
    step(
        "search_fountain_dialogue",
        StepKind.CUTSCENE,
        timeout=20.0,
        max_clicks=16,
        verify="item:pressure gauge",
        note="Searching the poisoned fountain opens dialogue; click through it to receive the gauge.",
    ),
    _walk("walk_manor_front_again", (3108, 3352, 0), tolerance=3.0, timeout=60.0),
    _door("enter_manor_again", (3108, 3353, 0), tolerance=3.0, target="Door"),
    _walk("walk_tube_room", (3111, 3364, 0), tolerance=2.5, timeout=30.0),
    step(
        "pick_rubber_tube",
        StepKind.LOOT,
        target="Rubber tube",
        world=(3111, 3367, 0),
        tolerance=3.0,
        timeout=15.0,
        max_attempts=6,
        verify="item:rubber tube",
        note="Ground floor room north of the staircase (contains an aggressive skeleton).",
    ),
    _walk("walk_main_stairs_again", (3109, 3364, 0), tolerance=2.5, timeout=30.0),
    step(
        "climb_manor_stairs_final_1",
        StepKind.INTERACT_OBJECT,
        target="Staircase",
        action="Climb-up",
        world=(3109, 3364, 0),
        tolerance=2.5,
        timeout=18.0,
        max_attempts=6,
        verify="plane:1",
    ),
    _walk("walk_spiral_stairs", (3106, 3364, 1), tolerance=2.5, timeout=30.0),
    step(
        "climb_spiral_stairs",
        StepKind.INTERACT_OBJECT,
        target="Staircase",
        action="Climb-up",
        world=(3105, 3363, 1),
        tolerance=3.0,
        timeout=18.0,
        max_attempts=6,
        verify="plane:2",
    ),
    _walk("walk_oddenstein", (3116, 3364, 2), tolerance=4.0, timeout=30.0),
    *_talk(
        "professor_oddenstein_ernest",
        "Professor Oddenstein",
        (3116, 3364, 2),
        options=(1, 2),
        tolerance=4.0,
    ),
    *_talk(
        "professor_oddenstein_hand_in",
        "Professor Oddenstein",
        (3116, 3364, 2),
        options=(1,),
        tolerance=4.0,
        conversation_verify="not_item:oil can",
        note="Hand over the oil can, pressure gauge and rubber tube to finish the quest.",
    ),
)

ERNEST_THE_CHICKEN = QuestDefinition(
    id="ernest_the_chicken",
    name="Ernest the Chicken",
    description=(
        "Complete Ernest the Chicken: accept Veronica's request, collect the fish "
        "food, poison, spade, key and rubber tube in Draynor Manor, solve the "
        "basement lever/door puzzle for the oil can, poison the fountain for the "
        "pressure gauge, then hand all three machine parts to Professor "
        "Oddenstein on the top floor."
    ),
    steps=tuple(_ERNEST_STEPS),
    quest_points=4,
    final_verify="reward",
    source="OSRS Wiki Ernest the Chicken quick guide (clean-room step encoding)",
)


QUESTS: tuple[QuestDefinition, ...] = (
    TUTORIAL_ISLAND,
    ERNEST_THE_CHICKEN,
    ROMEO_AND_JULIET,
)

_QUESTS_BY_KEY: dict[str, QuestDefinition] = {}
for _definition in QUESTS:
    for _key in (_definition.id, _definition.name):
        _QUESTS_BY_KEY[_key.strip().lower()] = _definition

_ALIASES = {
    "tutorial": "tutorial_island",
    "ernest": "ernest_the_chicken",
    "romeo": "romeo_and_juliet",
    "romeo & juliet": "romeo_and_juliet",
    "romeo and juliet": "romeo_and_juliet",
}


def list_quests() -> list[QuestDefinition]:
    """All bundled quest definitions in display order."""
    return list(QUESTS)


def quest_choices() -> list[str]:
    """Display names for the GUI quest picker."""
    return [quest.name for quest in QUESTS]


def get_quest_definition(key: str) -> QuestDefinition | None:
    """Resolve a quest by id, display name or a couple of short aliases."""
    text = " ".join(str(key or "").strip().lower().split())
    if not text:
        return None
    direct = _QUESTS_BY_KEY.get(text)
    if direct is not None:
        return direct
    alias = _ALIASES.get(text)
    if alias is not None:
        return _QUESTS_BY_KEY.get(alias)
    for quest in QUESTS:
        if text in quest.id or text in quest.name.lower():
            return quest
    return None
