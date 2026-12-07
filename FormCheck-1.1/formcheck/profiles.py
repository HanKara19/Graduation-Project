"""Local profile labels and workout groups, not authenticated accounts."""
from pathlib import Path
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime

class ProfileStore:
    def __init__(self, base: Path):
        base.mkdir(parents=True, exist_ok=True)
        self.path = base / 'profiles.sqlite3'
        with self.connect() as db:
            db.executescript('''CREATE TABLE IF NOT EXISTS profiles(id TEXT PRIMARY KEY, name TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS workouts(id TEXT PRIMARY KEY, profile_id TEXT NOT NULL REFERENCES profiles(id), name TEXT NOT NULL, created TEXT NOT NULL, next_set INTEGER NOT NULL DEFAULT 1);''')
            db.execute('INSERT OR IGNORE INTO profiles VALUES (?,?)', ('guest','Guest'))

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        try:
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def name(value):
        if not isinstance(value, str) or not 1 <= len(value.strip()) <= 60 or any(ord(c)<32 for c in value):
            raise ValueError('Enter a name of 1–60 characters.')
        return value.strip()

    def list(self):
        with self.connect() as db:
            return {'profiles':[dict(x) for x in db.execute('SELECT * FROM profiles ORDER BY name')],
                    'workouts':[dict(x) for x in db.execute('SELECT id,profile_id,name,created FROM workouts ORDER BY created DESC')]}

    def create_profile(self, name):
        row = {'id':uuid.uuid4().hex, 'name':self.name(name)}
        with self.connect() as db:
            db.execute('INSERT INTO profiles VALUES (?,?)',(row['id'],row['name']))
        return row

    def create_workout(self, profile, name):
        row = {'id':uuid.uuid4().hex, 'profile_id':profile,'name':self.name(name),'created':datetime.now().isoformat(timespec='seconds')}
        with self.connect() as db:
            if not db.execute('SELECT 1 FROM profiles WHERE id=?',(profile,)).fetchone():
                raise ValueError('Unknown profile.')
            db.execute('INSERT INTO workouts(id,profile_id,name,created) VALUES (?,?,?,?)',tuple(row.values()))
        return row

    def allocate_set(self, profile, workout=None):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            p = db.execute('SELECT * FROM profiles WHERE id=?',(profile,)).fetchone()
            if not p:
                raise ValueError('Unknown profile.')
            meta = {'profile_id':p['id'],'profile_name':p['name'],'workout_id':None,'workout_name':None,'set_number':None}
            if workout:
                w = db.execute('SELECT * FROM workouts WHERE id=? AND profile_id=?',(workout,profile)).fetchone()
                if not w:
                    raise ValueError('Workout does not belong to this profile.')
                meta.update(workout_id=w['id'],workout_name=w['name'],set_number=w['next_set'])
                db.execute('UPDATE workouts SET next_set=next_set+1 WHERE id=?',(workout,))
            return meta
