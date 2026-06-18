import os, sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import pytest
from tests.helpers import tiny_game, add_unit, snapshot


def two_board_game():
    eng = tiny_game(num_boards=2, width=6, height=6)
    for b in (0, 1):
        add_unit(eng, b, "Necromancer", 1, (0, 0))
        add_unit(eng, b, "Necromancer", 2, (5, 5))
    snapshot(eng)
    return eng


def test_resign_resets_and_offers_necro_choice():
    eng = two_board_game()
    eng.g.vp_to_win = 2  # so game doesn't end immediately
    eng.resign_board(0)
    eng.end_turn()  # side 1 resigned board 0; side 2 gets VP, now side 2's turn
    assert eng.g.vp[2] == 1
    b0 = eng.g.boards[0]
    # board reset: fresh necromancers + zombies
    assert b0.necromancer(1) is not None
    assert b0.necromancer(2) is not None
    # side 1 (resigner) is the only one allowed to move units on board 0
    assert b0.first_mover_after_reset == 1
    # it's side 2's turn; side 2 cannot move units on board 0
    z2 = add_unit(eng, 0, "Skeleton", 2, (3, 3))
    snapshot(eng)
    eng.g.boards[0].first_mover_after_reset = 1  # preserve after snapshot
    with pytest.raises(Exception):
        eng.move_unit(0, z2.id, (3, 2))


def test_necro_choice_replaces_placeholder():
    eng = two_board_game()
    eng.g.vp_to_win = 5
    eng.resign_board(0)
    eng.end_turn()  # now side 2's turn; choices offered
    b0 = eng.g.boards[0]
    choices = b0.necro_choices[2]
    assert choices and len(choices) == 3
    eng.choose_necromancer(0, choices[0])
    assert b0.necromancer(2).type == choices[0]
    assert b0.necro_choices[2] is None


def test_lock_clears_when_resigner_moves():
    eng = two_board_game()
    eng.g.vp_to_win = 5
    eng.resign_board(0)
    eng.end_turn()  # side 2
    eng.end_turn()  # back to side 1 -> lock should clear
    assert eng.g.boards[0].first_mover_after_reset is None
