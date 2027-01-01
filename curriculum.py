"""Compose 15 sequence-building patterns with 13 distinct query types.
The hand-worked intermediate sequences are independent of the candidate code.
"""
from textwrap import indent

nums = [[], [0], [3,1,3,2], [2,2,2], [4,0,1,2], [1,2,3]]
words = [[],["a"],["to","tea","to","ten"],["a","ab","abc"],["z","b","aa"],["hi","hi"]]
edges = [[],[[0,0]],[[0,1],[2,3],[1,2],[0,3]],[[1,2],[1,2]],[[3,1],[1,0]],[[0,2],[0,1],[1,3]]]

patterns = [
("Prefix sums","Running balance","Build cumulative sums.", nums,
 [[],[0],[3,4,7,9],[2,4,6],[4,4,5,7],[1,3,6]],
 "from itertools import accumulate\na=list(accumulate(x))","O(n)"),
("Recursion","Recursive unwind","Read the integers in reverse order.",nums,
 [[],[0],[2,3,1,3],[2,2,2],[2,1,0,4],[3,2,1]],
 """a=[]
def visit(i):
    if i<len(x):
        visit(i+1)
        a.append(x[i])
visit(0)""","O(n)"),
("Backtracking","Subset sums","List all subset sums in ascending order, including zero for the empty subset. Keep multiplicities.",nums,
 [[0],[0,0],[0,1,2,3,3,3,4,4,5,5,6,6,6,7,8,9],[0,2,2,2,4,4,4,6],[0,0,1,1,2,2,3,3,4,4,5,5,6,6,7,7],[0,1,2,3,3,4,5,6]],
 """a=[]
def visit(i,s):
    if i==len(x):
        a.append(s)
        return
    visit(i+1,s)
    visit(i+1,s+x[i])
visit(0,0)
a.sort()""","O(n 2^n)"),
("Heaps","Merge costs","Repeatedly merge the two smallest weights by adding them. Record each new weight in creation order.",nums,
 [[],[],[3,6,9],[4,6],[1,3,7],[3,6]],
 """import heapq
a=[]
heapq.heapify(x)
while len(x)>1:
    s=heapq.heappop(x)+heapq.heappop(x)
    a.append(s)
    heapq.heappush(x,s)""","O(n log n)"),
("Greedy","Record highs","Accept the first value and then only values strictly above every earlier value. Keep acceptance order.",nums,
 [[],[0],[3],[2],[4],[1,2,3]],
 """a=[]
for v in x:
    if not a or v>a[-1]: a.append(v)""","O(n)"),
("Sorting","Sorted gaps","Sort the integers and list differences between successive values (later minus earlier).",nums,
 [[],[],[1,1,0],[0,0],[1,1,2],[1,1]],
 "x.sort()\na=[v-u for u,v in zip(x,x[1:])]","O(n log n)"),
("Intervals","Covered spans","Merge touching or overlapping closed intervals [start,end]. List lengths (end minus start) from left to right.",
 [[],[[1,1]],[[4,7],[1,4],[9,10]],[[1,6],[2,4]],[[0,2],[5,8],[10,11]],[[2,4],[1,3],[7,7]]],
 [[],[0],[6,1],[5],[2,3,1],[3,0]],
 """merged=[]
for l,r in sorted(x):
    if merged and l<=merged[-1][1]:
        merged[-1][1]=max(r,merged[-1][1])
    else: merged.append([l,r])
a=[r-l for l,r in merged]""","O(n log n)"),
("Bit manipulation","Bit weights","For each nonnegative integer count its set bits, in input order.",nums,
 [[],[0],[2,1,2,1],[1,1,1],[1,0,1,1],[1,1,2]],
 "a=[v.bit_count() for v in x]","O(n) for fixed-width integers"),
("Tries","Prefix traffic","For each lowercase word, count all input words starting with it, including duplicates.",words,
 [[],[1],[2,1,2,1],[3,2,1],[1,1,1],[2,2]],
 """root={}
ends=[]
for w in x:
    t=root
    for ch in w:
        t=t.setdefault(ch,{})
        t[0]=t.get(0,0)+1
    ends.append(t)
a=[t[0] for t in ends]""","O(total characters)"),
("Union find","Network growth","Start with four isolated nodes 0–3. After each undirected edge, record the size of node 0's component.",edges,
 [[],[1],[2,2,4,4],[1,1],[1,3],[2,3,4]],
 """p=list(range(4))
def find(i):
    while p[i]!=i: i=p[i]
    return i
a=[]
for u,v in x:
    p[find(u)]=find(v)
    a.append(sum(find(i)==find(0) for i in range(4)))""","O(n) for four nodes"),
("Graphs","Outgoing degrees","For directed edges on nodes 0–3, list outgoing edge counts in node order. Count every edge once.",edges,
 [[0,0,0,0],[1,0,0,0],[2,1,1,0],[0,2,0,0],[0,1,0,1],[2,1,0,0]],
 "a=[0]*4\nfor u,v in x: a[u]+=1","O(n)"),
("Hashing","Occurrence ranks","Assign each integer its one-based occurrence number among equal values seen so far.",nums,
 [[],[1],[1,1,2,1],[1,2,3],[1,1,1,1],[1,1,1]],
 "a=[]\nd={}\nfor v in x:\n    d[v]=d.get(v,0)+1\n    a.append(d[v])","O(n) expected"),
("Sliding window","Adjacent peaks","Record the maximum of each consecutive pair in left-to-right order.",nums,
 [[],[],[3,3,3],[2,2],[4,1,2],[2,3]],
 "a=[max(u,v) for u,v in zip(x,x[1:])]","O(n)"),
("Dynamic programming","Nonadjacent rewards","For each nonempty prefix record the largest sum obtainable by picking nonadjacent positions. Picking nothing is allowed.",nums,
 [[],[0],[3,3,6,6],[2,2,4],[4,4,5,6],[1,2,4]],
 "a=[]\nu=v=0\nfor w in x:\n    u,v=v,max(v,u+w)\n    a.append(v)","O(n)"),
("Binary search","Insertion ranks","For each value, count strictly smaller elements in the entire input. Keep input order.",nums,
 [[],[0],[2,0,2,1],[0,0,0],[3,0,1,2],[0,1,2]],
 "from bisect import bisect_left\nb=sorted(x)\na=[bisect_left(b,v) for v in x]","O(n log n)")
]

queries = [
 ("distinct count","the number of distinct values","len(set(a))"),
 ("odd entries","the odd values in order","[v for v in a if v%2]"),
 ("energy","the sum of squared values","sum(v*v for v in a)"),
 ("spread","maximum minus minimum, or 0 if empty","max(a)-min(a) if a else 0"),
 ("first peak","the zero-based index of the first maximum, or -1 if empty","a.index(max(a)) if a else -1"),
 ("rises","the count of strict increases between neighbors","sum(v>u for u,v in zip(a,a[1:]))"),
 ("frequency table","a dictionary of decimal string values to counts","dict(__import__('collections').Counter(map(str,a)))"),
 ("alternating total","the alternating sum starting with plus","sum(a[::2])-sum(a[1::2])"),
 ("threshold positions","zero-based indices of entries at least 2","[i for i,v in enumerate(a) if v>=2]"),
 ("running maxima","the maximum of each nonempty prefix in order","list(__import__('itertools').accumulate(a,max))"),
 ("total variation","the sum of absolute differences between neighbors","sum(abs(u-v) for u,v in zip(a,a[1:]))"),
 ("first appearances","distinct values in first-seen order","list(dict.fromkeys(a))"),
 ("suffix totals","sums of nonempty suffixes in increasing start-index order","list(__import__('itertools').accumulate(a[::-1]))[::-1]")
]

def additions():
    for topic,name,task,inputs,expected,body,cost in patterns:
        for title,query,expr in queries:
            cases=[[f"Example {i+1}",x,eval(expr,{"a":a})] for i,(x,a) in enumerate(zip(inputs,expected))]
            source="def solve(x):\n"+indent(body,"    ")+"\n    return "+expr
            baseline=source.replace("    return "+expr,"    a=a[:-1]\n    return "+expr)
            if (name,title) in {("Covered spans","rises"),("Prefix traffic","rises"),("Outgoing degrees","first peak"),("Outgoing degrees","threshold positions"),("Nonadjacent rewards","odd entries")}:
                baseline=baseline.replace("a=a[:-1]","a=[1]+a" if title=="odd entries" else "a=[0]+a")
            yield dict(name=name+" · "+title,topic=topic,level="Medium",
                       constraint="Use the input format shown. At most 12 items, nonempty words, nonnegative integers.",
                       prompt=task+" From this sequence return "+query+".",samples=[baseline,source],cases=cases,cost=cost)
