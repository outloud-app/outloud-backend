"""Choose active projects after a downgrade. All saved projects still count."""
from fastapi import HTTPException


def status(db, owner, project, terms, *, select=False):
    # Callers changing the selection or starting a run hold BEGIN IMMEDIATE.
    cap = terms.get('projects')
    if cap is None:
        return {'active': True, 'choices_left': 0}
    saved = {row[0] for row in db.execute('SELECT id FROM projects WHERE owner=?', (owner,))}
    if project not in saved:
        raise HTTPException(404, 'Project unavailable.')
    if len(saved) <= cap:
        return {'active': True, 'choices_left': 0}
    db.execute("""CREATE TABLE IF NOT EXISTS active_projects(
        owner TEXT, cap INTEGER, project TEXT, PRIMARY KEY(owner,cap,project))""")
    chosen = saved.intersection(row[0] for row in db.execute(
        'SELECT project FROM active_projects WHERE owner=? AND cap=?', (owner, cap)))
    if select and project not in chosen:
        if len(chosen) >= cap:
            raise HTTPException(409, 'All active projects have already been chosen.')
        db.execute('INSERT INTO active_projects VALUES(?,?,?)', (owner, cap, project))
        if not chosen:
            db.executemany('DELETE FROM research_schedule WHERE project=?', [(p,) for p in saved])
        chosen.add(project)
    return {'active': project in chosen, 'choices_left': cap - len(chosen)}


def require_active(db, owner, project, terms):
    if terms and not status(db, owner, project, terms)['active']:
        raise HTTPException(409, 'Choose an active project in Project Settings before refreshing.')
