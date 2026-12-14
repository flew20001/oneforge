"""Exploratory semantic regressions, each with a witness and baseline answer."""
WITNESSES = {
    'split': [
        ('Reverse ties',[1,[1,1]],[1,0]),
        ('Favor input order over remainder',[1,[1,3]],[0,1]),
        ('Round each separately',[1,[1,1]],[1,0]),
        ('Drop zero-weight slots',[2,[1,0]],[2,0])],
    'merge': [
        ('Merge touching',[[0,1],[1,2]],[[0,1],[1,2]]),
        ('Shrink on containment',[[0,5],[2,3]],[[0,5]]),
        ('Keep empty ranges',[[2,2]],[]),
        ('Sort by end first',[[1,3],[0,4]],[[0,4]])],
    'cart': [
        ('Only first discount',[[2]*6,0],9),
        ('Skip sorting',[[1,2,4],0],6),
        ('Coupon after tax',[[100],20],86),
        ('Half to even',[[60],0],65)],
    'fifo': [
        ('Sell newest first',[[1,2],[1,3],[-1,0]],3),
        ('Treat negative sale cost as invalid',[[1,1],[-1,-1]],0),
        ('Reject sale spanning two lots',[[1,2],[2,1],[-2,0]],1),
        ('Reject free stock',[[1,0]],0)],
    'route': [
        ('Miss exact departures',[2,[[2,4,0]]],2),
        ('Allow travel before first departure',[1,[[9,3,0]]],9),
        ('Reset clock between legs',[0,[[0,1,4],[0,3,1]]],7),
        ('Round wait down',[4,[[0,3,0]]],6)],
    'rank': [
        ('Keep latest score',[['z',2],['z',1]],[['z',2,1]]),
        ('Break ties by ID',[['z',1],['a',1]],[['z',1,1],['a',1,1]]),
        ('Skip ranks after ties',[['a',2],['b',2],['c',1]],[['a',2,1],['b',2,1],['c',1,2]]),
        ('Order ties by best-score arrival',[['z',1],['a',2],['z',2]],[['z',2,1],['a',2,1]])],
    'expiry': [
        ('Refresh on hit',[2,[[0,'x'],[1,'x'],[2,'x']]],[False,True,False]),
        ('Include deadline',[1,[[0,'x'],[1,'x']]],[False,False]),
        ('Single shared key',[1,[[0,'a'],[0,'b']]],[False,False]),
        ('Reject simultaneous requests',[0,[[0,'x'],[0,'x']]],[False,False])],
    'ledger': [
        ('Ignore conflicting amounts',[2,[['x',1],['x',2]]],None),
        ('Check only closing balance',[0,[['a',-1],['b',2]]],None),
        ('Deduplicate only adjacent retries',[0,[['a',1],['b',1],['a',1]]],2),
        ('Treat zero delta as unseen',[1,[['x',0],['x',1]]],None)]
}


def changed(task,x,y,m):
    if x is None or (y is None and task!='ledger'):
        return y
    if task=='split':
        cents,w=x
        total=sum(w)
        if m==3:
            return [v for v,q in zip(y,w) if q]
        if m==2:
            return [(2*cents*q+total)//(2*total) for q in w]
        base=[cents*q//total for q in w]
        order=list(range(len(w)))
        if m==0:
            order.sort(key=lambda i: (cents*w[i]%total,i),reverse=True)
        for i in order[:cents-sum(base)]:
            base[i]+=1
        return base
    if task=='merge':
        out=[]
        for a,b in sorted(x,key=lambda v:(v[1],v[0]) if m==3 else tuple(v)):
            if a==b and m!=2:
                continue
            if out and (a<out[-1][1] or (m==0 and a==out[-1][1])):
                out[-1][1]=b if m==1 else max(b,out[-1][1])
            else:
                out.append([a,b])
        return out
    if task=='cart':
        prices,c=x
        s=prices if m==1 else sorted(prices,reverse=True)
        cost=sum(s)-sum(s[2:3] if m==0 else s[2::3])
        if m==2:
            return max(0,cost+(cost*3+20)//40-c)
        base=max(0,cost-c)
        q,r=divmod(3*base,40)
        return base+q+int(r>20 or (r==20 and (m!=3 or q%2==1)))
    if task=='fifo':
        stock=[]
        for q,cost in x:
            if q>0:
                if m==3 and not cost:
                    return None
                stock.append([q,cost])
            else:
                if (m==1 and cost<0) or (m==2 and stock[0][0]<-q):
                    return None
                i=-1 if m==0 else 0
                while q<0:
                    take=min(-q,stock[i][0])
                    stock[i][0]-=take
                    q+=take
                    if not stock[i][0]:
                        stock.pop(i)
        return sum(q*c for q,c in stock)
    if task=='route':
        t,legs=x
        for first,p,d in legs:
            if m==2:
                t=x[0]
            steps=(t-first+p-1)//p
            if m==0 and (t-first)%p==0:
                steps+=1
            if m==3:
                steps=(t-first)//p
            t=first+p*(steps if m==1 else max(0,steps))+d
        return t
    if task=='rank':
        scores={}
        arrival={}
        for i,(key,v) in enumerate(x):
            if key not in scores or v>scores[key] or m==0:
                arrival[key]=i
                scores[key]=v
        order=sorted(scores,key=lambda k:(-scores[k],k if m==1 else arrival[k] if m==3 else 0))
        out=[]
        rank=0
        for i,k in enumerate(order):
            if i==0 or scores[k]!=scores[order[i-1]]:
                rank=i+1 if m==2 else rank+1
            out.append([k,scores[k],rank])
        return out
    if task=='expiry':
        ttl,events=x
        cache={}
        out=[]
        prev=None
        for t,k in events:
            if m==3 and t==prev:
                return None
            prev=t
            if m==2:
                k=''
            hit=k in cache and (t<=cache[k] if m==1 else t<cache[k])
            if not hit or m==0:
                cache[k]=t+ttl
            out.append(hit)
        return out
    balance,events=x
    if balance<0:
        return None
    prev=None
    seen={}
    for k,d in events:
        if k in seen and not (m==3 and seen[k]==0):
            if seen[k]!=d:
                if m==0:
                    continue
                return None
            if m!=2 or prev==k:
                continue
        balance+=d
        if balance<0 and m!=1:
            return None
        seen[k]=d
        prev=k
    return balance if balance>=0 else None
