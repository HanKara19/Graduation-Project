from concurrent.futures import ThreadPoolExecutor
import pytest
from formcheck.profiles import ProfileStore
from formcheck.history import compare_entries


def test_profile_workout_persists(tmp_path):
    s = ProfileStore(tmp_path)
    p = s.create_profile('Deneme')
    w = s.create_workout(p['id'], 'Antrenman')
    assert s.allocate_set(p['id'], w['id'])['set_number'] == 1
    reopened = ProfileStore(tmp_path)
    assert reopened.allocate_set(p['id'], w['id'])['set_number'] == 2
    assert any(x['id']==p['id'] for x in reopened.list()['profiles'])
    assert reopened.allocate_set('guest')['set_number'] is None


def test_set_allocation_concurrent(tmp_path):
    s = ProfileStore(tmp_path)
    w = s.create_workout('guest', 'Workout')
    with ThreadPoolExecutor(max_workers=4) as pool:
        numbers = list(pool.map(lambda _: s.allocate_set('guest', w['id'])['set_number'], range(8)))
    assert sorted(numbers) == list(range(1,9))


def test_wrong_profile_and_invalid_name(tmp_path):
    s=ProfileStore(tmp_path)
    w=s.create_workout('guest','Test')
    p=s.create_profile('Other')
    with pytest.raises(ValueError): s.allocate_set(p['id'],w['id'])
    with pytest.raises(ValueError): s.create_profile('  ')


def test_compare_different_profiles():
    rows=[{'id':'a','exercise':'squat','mode':'demo','group':{'profile_id':'guest'}},{'id':'b','exercise':'squat','mode':'demo','group':{'profile_id':'other'}}]
    with pytest.raises(ValueError): compare_entries(rows,'a','b')
