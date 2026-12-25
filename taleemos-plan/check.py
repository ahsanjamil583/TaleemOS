"""Read the local tracker and show ready work. Python 3.9+, standard library only."""
import json, sys, re
from pathlib import Path
from collections import Counter
root=Path(__file__).resolve().parent
def get_ready(tasks,status):
    if set(tasks)!=set(status): raise ValueError('IDs in progress.json differ from tasks.json')
    completed=set()
    deferred=set()
    messages=[]
    for key,r in status.items():
        s=r['status']
        if s not in ('todo','active','review','blocked','done','deferred'):raise ValueError('Unknown status for '+key)
        if s=='deferred' and key=='T53' and status['T54']['status']!='deferred': raise ValueError('Defer T54 as well')
        if s=='done':
            if not re.fullmatch('[0-9a-fA-F]{7,64}',r['revision'].strip()) or not r['evidence'].strip():
                raise ValueError('Add an integrated commit hash and evidence for '+key)
            completed.add(key)
        if s=='deferred':
            if not 53<=int(key[1:])<=58 or not r['reason'].strip() or not r['owner'].strip():
                raise ValueError('Only T53–T58 can be deferred, with owner and reason: '+key)
            deferred.add(key)
        if s=='blocked' and not r['reason'].strip(): raise ValueError('Add blocking reason for '+key)
        if s in ('active','review','blocked'): messages.append(key+' '+s+' '+r['owner']+' '+r['reason'])
    result=[]
    for key,t in tasks.items():
        deps=set(t['depends'])
        if not deps.issubset(tasks) or any(d>=key for d in deps): raise ValueError('Invalid dependency for '+key)
        missing=deps-completed
        if key=='T59': missing-=deferred
        if key=='T54' and 'T53' in deferred and key not in deferred: raise ValueError('Defer T54 too if omitting T53')
        s=status[key]['status']
        if missing and s in ('active','review','done'):raise ValueError(key+' still needs '+', '.join(sorted(missing)))
        if s=='todo' and not missing: result.append(key)
    return result,messages
if __name__=='__main__':
    try:
        tasks=json.loads((root/'tasks.json').read_text(encoding='utf-8'))
        status=json.loads((root/'progress.json').read_text(encoding='utf-8'))
        ready,notes=get_ready(tasks,status)
        print('Tracker only. Always verify commits, evidence and school approval separately.')
        print(dict(Counter(d['status'] for d in status.values())))
        for n in notes: print(n)
        print('Ready tickets:',', '.join(ready) or 'none')
        for k in ready: print(k+'  '+tasks[k]['name']+'  tickets/'+k+'.md')
    except (ValueError, KeyError, OSError,TypeError) as e:
        sys.exit('Tracker error: '+str(e))
