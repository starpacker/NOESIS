"""Pure paired summaries. Keep absent arms as intervals."""
def paired(rows):
    complete = [(x,y) for x,y in rows if x is not None and y is not None]
    lo = sum((y if y is not None else 0)-(x if x is not None else 1) for x,y in rows)
    hi = sum((y if y is not None else 1)-(x if x is not None else 0) for x,y in rows)
    n = len(complete)
    good = sum(x for x,y in complete)
    rescue = complete.count((0,1))
    harm = complete.count((1,0))
    return dict(planned=len(rows), complete=n,
                p=good/n if n else None, r=rescue/(n-good) if n>good else None,
                d=harm/good if good else None, unchanged=(n-rescue-harm)/n if n else None,
                table={str(x)+str(y):complete.count((x,y)) for x in (0,1) for y in (0,1)},
                mean=sum(y-x for x,y in complete)/len(complete) if complete else None,
                bounds=[lo/len(rows),hi/len(rows)] if rows else None)


def gates(audit, software):
    p, h = audit['p'], audit['h']
    return dict(S=software, L=audit['complete_e']>=23 and audit['n_e']==24,
                K=all(audit[k] for k in ('used','choice','reeval')),
                P=(p['complete']>=8 and p['complete']>=.9*p['planned'] and
                   h['planned']==12 and h['complete']>=11 and audit['changed']),
                I=audit['verified'])


def chart(points):
    """Three precommitted snapshots. Missing observations do not become zero."""
    elements=['<svg xmlns="http://www.w3.org/2000/svg" width="660" height="315">',
              '<rect width="660" height="315" fill="white"/>',
              '<text x="24" y="28">Blue: predicted | green: observed | range -1 to +1</text>',
              '<path stroke="#999" d="M25 151H635"/>']
    for i,point in enumerate(points):
        x=125+200*i
        for j,value in enumerate((point['predicted'],point['observed']['mean'])):
            if value is None:
                continue
            y=151-100*value
            color=['#275589','#007b54'][j]
            elements.append(f'<circle cx="{x+j*38}" cy="{y}" r="6" fill="{color}"/>')
        elements.append(f'<text x="{x-59}" y="282">Step {i+1} | active {point["size"]}</text>')
    return '\n'.join(elements+['</svg>'])
