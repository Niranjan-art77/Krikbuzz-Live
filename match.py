import random

teams = ['India','Australia']
players = ['Gill Kohli Sharma Iyer Pant Pandya Jadeja Patel Kuldeep Bumrah Siraj'.split(),
           'Head Marsh Smith Maxwell Inglis David Green Cummins Starc Zampa Hazlewood'.split()]
rosters = dict(zip(teams,players)) | {
    'England':'Salt Buttler Brook Livingstone Duckett Curran Moeen Archer Rashid Wood Topley'.split(),
    'New Zealand':'Allen Conway Williamson Mitchell Phillips Ravindra Santner Ferguson Boult Southee Sodhi'.split(),
    'South Africa':'Hendricks Markram Klaasen Miller Stubbs Jansen Maharaj Rabada Nortje Ngidi Shamsi'.split(),
    'Pakistan':'Rizwan Babar Fakhar Saim Iftikhar Shadab Nawaz Shaheen Rauf Naseem Abrar'.split(),
}
fixtures = {
    'ind-aus':('India','Australia'),
    'ind-eng':('India','England'),
    'ind-nz':('India','New Zealand'),
    'aus-sa':('Australia','South Africa'),
    'ind-pak':('India','Pakistan'),
}
default_fixture='ind-aus'
buckets = ['0-5','6-10','11+']

def points(pick, runs):
    return [10,3,0][abs(buckets.index(pick)-int(runs>5)-int(runs>10))]

def next_over(s):
    if not s or s['finished']:
        return (s['round']+1 if s else 1,1,1)
    if s['end']:
        return s['round'],2,1
    return s['round'],s['innings'],s['over']+1

def deliver(prev, event=None, fixture=None):
    if not prev or prev['end']:
        r,i,o = next_over(prev)
        selected=fixture if i==1 and fixture in fixtures else prev.get('fixture',default_fixture) if i==2 else default_fixture
        matchup=list(fixtures[selected])
        s = dict(round=r,innings=i,fixture=selected,teams=matchup,team=matchup[i-1],target=prev['score']+1 if i==2 else None,
                 score=0,wickets=0,legalBalls=0,pair=[0,1],stats=prev['stats'].copy() if i==2 else {},
                 batting={},bowling={},overHistory=[],extras=0,fours=0,sixes=0,
                 seq=prev['seq'] if prev else 0)
    else:
        s = {**prev,'pair':prev['pair'][:],'stats':prev['stats'].copy(),
             'batting':{k:v.copy() for k,v in prev.get('batting',{}).items()},
             'bowling':{k:v.copy() for k,v in prev.get('bowling',{}).items()},
             'overHistory':[v.copy() for v in prev.get('overHistory',[])]}
    n = s['legalBalls']
    over = n//6+1
    if s.get('over') != over:
        s.update(overRuns=0,recent=[])
    matchup=s.get('teams',teams)
    bat,other = rosters[matchup[s['innings']-1]],rosters[matchup[2-s['innings']]]
    name = bat[s['pair'][0]]
    bowler=other[10-(over-1)%5]
    e = event or random.choice(['0']*8+['1']*9+['2']*3+['4']*4+['6']*2+['W']*2+['Wd','Nb'])
    legal = e not in ('Wd','Nb')
    runs = int(e) if e.isdigit() else int(not legal)
    s['score'] += runs
    s['overRuns'] += runs
    s['legalBalls'] += legal
    s['stats'][name] = s['stats'].get(name,0)+(runs if legal else 0)
    b=s['batting'].setdefault(name,dict(runs=0,balls=0,fours=0,sixes=0,out=False))
    b['runs']+=runs if legal else 0
    b['balls']+=int(legal)
    b['fours']+=int(e=='4')
    b['sixes']+=int(e=='6')
    b['out']=e=='W'
    bowl=s['bowling'].setdefault(bowler,dict(balls=0,runs=0,wickets=0))
    bowl['balls']+=int(legal)
    bowl['runs']+=runs
    bowl['wickets']+=int(e=='W')
    s['extras']=s.get('extras',0)+int(not legal)
    s['fours']=s.get('fours',0)+int(e=='4')
    s['sixes']=s.get('sixes',0)+int(e=='6')
    if e=='W':
        s['wickets'] += 1
        s['pair'][0] = s['wickets']+1
    elif legal and runs%2:
        s['pair'].reverse()
    count = s['legalBalls']
    if legal and count%6==0:
        s['pair'].reverse()
    end = count==120 or s['wickets']==10 or s['score'] >= (s['target'] or 99999)
    if (legal and count%6==0) or end:
        s['overHistory'].append(dict(over=over,runs=s['overRuns'],score=s['score'],wickets=s['wickets']))
    line = {'Wd':'Wide, one extra','Nb':'No ball, one extra','W':'Wicket!','0':'Dot ball',
            '4':'FOUR!','6':'SIX!','1':'Single','2':'Two runs'}[e]
    s.update(type='ball',seq=s['seq']+1,over=over,ball=n%6+1,legal=legal,runs=runs,
             wicket=e=='W',event=e,batter=name,bowler=bowler,
             recent=s['recent']+[e],overs=f'{count//6}.{count%6}',
             runRate=round(6*s['score']/count,2) if count else 0,
             commentary=f'{name} • {line}',end=end,finished=end and s['innings']==2)
    return s
