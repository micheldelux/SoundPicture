#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SoundPicture – Copyright (C) 2026 a SoundPicture szerzői / the SoundPicture authors
# Szabad szoftver, GNU GPL 3. változat (vagy későbbi) – lásd LICENSE.txt. Garancia nélkül.
# Free software under the GNU GPL v3 or later – see LICENSE.txt. No warranty.
"""arr2aaf – SSL Soundscape .ARR -> AAF átalakító (kísérleti).

Használat:  python arr2aaf.py projekt.ARR [--wavdir=MAPPA]
Paraméter nélkül fájlválasztó ablakot nyit. A kimenet az ARR mellé kerül (.aaf).
Átvitt tartalom: sávok, klipek (pozíció, vágás, hossz), hangerő, fade-ek, hangfájl-hivatkozások.
Nem kerül át: keverő, pluginek, automatizálás.
"""
import struct, copy, os, random, time, urllib.parse


class CFB:
    def __init__(s,path):
        d=s.d=(path if isinstance(path,(bytes,bytearray)) else open(path,'rb').read())
        s.ss=1<<struct.unpack_from('<H',d,30)[0]; s.mss=1<<struct.unpack_from('<H',d,32)[0]
        nfat,s.dirstart,_,s.cutoff,s.minifat,nmf,s.difat,ndif=struct.unpack_from('<IIIIIIII',d,44)
        s.fat=[]
        for x in struct.unpack_from('<109I',d,76):
            if x<0xFFFFFFFA: s.fat+=struct.unpack('<%dI'%(s.ss//4),s.sec(x))
        raw=s.chain_read(s.dirstart); s.ents=[]
        for i in range(len(raw)//128):
            e=raw[i*128:(i+1)*128]; nl=struct.unpack_from('<H',e,64)[0]
            st,sz=struct.unpack_from('<IQ',e,116)
            s.ents.append(dict(i=i,name=e[:max(nl-2,0)].decode('utf-16le','replace'),typ=e[66],start=st,size=sz,
              lrc=struct.unpack_from('<III',e,68),clsid=e[80:96]))
        s.mini=s.chain_read(s.ents[0]['start']); mb=s.chain_read(s.minifat); s.mf=struct.unpack('<%dI'%(len(mb)//4),mb)
    def sec(s,x): return s.d[s.ss+x*s.ss:s.ss+(x+1)*s.ss]
    def chain_read(s,x):
        out=[]
        while x<0xFFFFFFFA and len(out)<100000: out.append(s.sec(x)); x=s.fat[x]
        return b''.join(out)
    def stream(s,e):
        if e['size']<s.cutoff:
            out=b'';x=e['start']
            while x<0xFFFFFFFA and len(out)<e['size']: out+=s.mini[x*s.mss:(x+1)*s.mss]; x=s.mf[x]
            return out[:e['size']]
        return s.chain_read(e['start'])[:e['size']]
    def tree(s):
        T={}
        def walk(i,p):
            if i==0xFFFFFFFF: return
            l,r,c=s.ents[i]['lrc']; walk(l,p); walk(r,p); q=p+'/'+s.ents[i]['name']
            if s.ents[i]['typ']==2: T[q]=s.stream(s.ents[i])
            if s.ents[i]['typ'] in (1,5): walk(c,q)
        walk(s.ents[0]['lrc'][2],''); return T
def read_tree(path): return CFB(path).tree()
def props(b):
    n=struct.unpack_from('<H',b,2)[0]; off=4+n*6; out=[]
    for k in range(n):
        pid,fmt,sz=struct.unpack_from('<HHH',b,4+k*6); out.append((pid,fmt,b[off:off+sz])); off+=sz
    return out



class Node:
    def __init__(s,name,typ,clsid=b'\0'*16,data=b''):
        s.name=name; s.typ=typ; s.clsid=clsid; s.data=data; s.children=[]
        s.state=0; s.ctime=0; s.mtime=0
    def add(s,n): s.children.append(n); return n

def load_nodes(path):
    c=CFB(path); ents=c.ents
    def build(i):
        e=ents[i]; n=Node(e['name'],e['typ'],e['clsid'],c.stream(e) if e['typ']==2 else b'')
        if e['typ'] in (1,5):
            def coll(j):
                if j==0xFFFFFFFF: return
                l,r,ch=ents[j]['lrc']; coll(l); n.children.append(build(j)); coll(r)
            coll(e['lrc'][2])
        return n
    root=build(0); root.name='Root Entry'; return root

def _key(n): return (len(n.name), n.name.upper())

def write_cfb(root,path):
    SS=4096; MS=64
    # flatten directory
    flat=[]
    def add(n):
        n.idx=len(flat); flat.append(n)
    # mélységi sorrend, minden tárolón belül a 'properties' elöl (ahogy az AAF SDK írja)
    def assign(n):
        add(n)
        kids=sorted(n.children,key=lambda c:0 if c.name=='properties' else 1)
        for ch in kids: assign(ch)
    assign(root)
    # build sibling trees
    def build_tree(nodes,lo,hi,depth,maxd):
        if lo>hi: return 0xFFFFFFFF
        mid=(lo+hi)//2; n=nodes[mid]
        n.left=build_tree(nodes,lo,mid-1,depth+1,maxd); n.right=build_tree(nodes,mid+1,hi,depth+1,maxd)
        n.color=1 if depth==maxd and (hi-lo+1)==1 and False else 1
        return n.idx
    def tree_of(n):
        kids=sorted(n.children,key=_key)
        for k in kids: k.left=k.right=0xFFFFFFFF; k.color=1
        if kids:
            import math
            full=int(math.log2(len(kids)+1))  # levels fully filled
            def rec(lo,hi,d):
                if lo>hi: return 0xFFFFFFFF
                m=(lo+hi)//2; k=kids[m]
                k.left=rec(lo,m-1,d+1); k.right=rec(m+1,hi,d+1)
                k.color=0 if d>full else 1   # 0 red, 1 black; csak a hiányos legalsó szint piros (korábban: piros-piros)
                return k.idx
            n.child=rec(0,len(kids)-1,1)
        else: n.child=0xFFFFFFFF
        for k in kids: tree_of(k)
    root.left=root.right=0xFFFFFFFF; root.color=1
    tree_of(root)
    # streams
    mini=bytearray(); minifat=[]
    big=[]  # (node, data)
    for n in flat:
        if n.typ!=2: n.start=0xFFFFFFFF; n.size=0; continue   # tároló: FREESECT, mint az SDK-ban
        if len(n.data)==0: n.start=0xFFFFFFFE; n.size=0; continue
        if len(n.data)<4096:
            first=len(mini)//MS; cnt=(len(n.data)+MS-1)//MS
            mini+=n.data+b'\0'*(cnt*MS-len(n.data))
            for k in range(cnt): minifat.append(first+k+1 if k<cnt-1 else 0xFFFFFFFE)
            n.start=first; n.size=len(n.data); n.mini=True
        else:
            n.size=len(n.data); n.mini=False; big.append(n)
    # sector plan
    ndir=(len(flat)+SS//128-1)//(SS//128)
    nmini=(len(mini)+SS-1)//SS if mini else 0
    nmf=(len(minifat)*4+SS-1)//SS if minifat else 0
    nbig=sum((len(n.data)+SS-1)//SS for n in big)
    nfat=1
    while True:
        total=ndir+nmini+nmf+nbig+nfat
        need=(total*4+SS-1)//SS
        if need<=nfat: break
        nfat=need
    assert nfat<=109
    fat=[0xFFFFFFFF]*(nfat*(SS//4))
    pos=0
    def alloc(n):
        nonlocal pos
        s=pos; 
        for k in range(n): fat[pos+k]=pos+k+1 if k<n-1 else 0xFFFFFFFE
        pos+=n; return s
    dirstart=alloc(ndir)
    if mini:
        root.start=alloc(nmini); root.size=len(mini)
    else: root.start=0xFFFFFFFF; root.size=0
    mfstart=alloc(nmf) if nmf else 0xFFFFFFFE
    fatstart=pos
    for k in range(nfat): fat[pos+k]=0xFFFFFFFD
    pos+=nfat
    for n in big: n.start=alloc((len(n.data)+SS-1)//SS)
    # directory bytes
    out=bytearray()
    ft=struct.pack('<Q', int((time.time()+11644473600)*10**7))   # FILETIME: minden bejegyzés kap időbélyeget
    for n in flat:
        nm=n.name.encode('utf-16le')[:62]
        e=nm+b'\0'*(64-len(nm))
        e+=struct.pack('<H',len(nm)+2 if n.name else 0)
        e+=struct.pack('<BB',n.typ,n.color)
        e+=struct.pack('<III',n.left,n.right,n.child if n.typ in (1,5) else 0xFFFFFFFF)
        e+=n.clsid+struct.pack('<I',n.state)+ft+ft
        e+=struct.pack('<IQ',n.start,n.size)
        out+=e
    free=struct.pack('<HBBIII',0,0,1,0xFFFFFFFF,0xFFFFFFFF,0xFFFFFFFF)
    free=b'\0'*64+free+b'\0'*(128-64-len(free)); 
    free=b'\0'*66+b'\0\0'+struct.pack('<III',0xFFFFFFFF,0xFFFFFFFF,0xFFFFFFFF)+b'\0'*20+ft+ft+struct.pack('<IQ',0xFFFFFFFF,0)
    while len(out)<ndir*SS: out+=free
    body=bytearray(out)
    if mini: body+=bytes(mini)+b'\0'*(nmini*SS-len(mini))
    if nmf:
        mf=b''.join(struct.pack('<I',x) for x in minifat); mf+=b'\xff'*(nmf*SS-len(mf)); body+=mf
    body+=b''.join(struct.pack('<I',x) for x in fat)
    for n in big: body+=n.data+b'\0'*((-len(n.data))%SS)
    # A fejléc CLSID mezője az AAF fájlaláírás (AAF 4K bináris). Az AAF SDK ebből ismeri fel,
    # hogy AAF fájlról van szó; ha nulla, a Nuendo nem olvassa be, a Soundscape összeomlik.
    AAF_SIG=bytes.fromhex('0102010d00020000060e2b3403020101')
    hdr=b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'+AAF_SIG+struct.pack('<HHHHH',0x3E,4,0xFFFE,12,6)+b'\0'*6
    hdr+=struct.pack('<IIIIIIIII',ndir,nfat,dirstart,1,4096,mfstart if nmf else 0xFFFFFFFE,nmf,0xFFFFFFFF,0)
    difat=[fatstart+k for k in range(nfat)]+[0xFFFFFFFF]*(109-nfat)
    hdr+=b''.join(struct.pack('<I',x) for x in difat)
    hdr+=b'\0'*(SS-len(hdr))
    open(path,'wb').write(hdr+bytes(body))

def tree_dict(root):
    out={}
    def w(n,p):
        q=p+'/'+n.name
        out[q]=(n.typ,n.clsid.hex(),n.data if n.typ==2 else None)
        for c in n.children: w(c,q)
    w(root,''); return out

# ---------------- ARR olvasó
import sys, json
REC0 = 0x340C      # az első rekord kezdete
REC_SIZE = 0x80    # rekordméret
HEAD0 = 0x300C     # sávonkénti első rekord indexe (FFFFFFFF = nincs)
UNITY = 32768.0    # 32768 = 0 dB

def u32(b, o):
    return struct.unpack_from('<I', b, o)[0]

def read_strings(b, start):
    """A rekordok után: [n][n+1][n bájtnyi NUL-lezárt string]. Visszaadja (stringek, vég)."""
    for p in range(start, len(b) - 12, 4):
        n = u32(b, p)
        if 8 < n < 2000 and u32(b, p + 4) == n + 1:
            blk = b[p + 8:p + 8 + n]
            if blk.endswith(b'\0') and blk[:2].endswith(b':\0') or blk[1:3] == b':\0':
                parts = blk.split(b'\0')[:-1]
                return [x.decode('cp1252', 'replace') for x in parts], p + 8 + n
    return [], None

def read_rate(b, end):
    if end is None:
        return None
    for o in range(end, min(end + 8, len(b) - 4)):
        v = u32(b, o)
        if v in (22050, 32000, 44100, 48000, 88200, 96000, 176400, 192000):
            return v
    return None

RATES = (22050, 32000, 44100, 48000, 88200, 96000, 176400, 192000)

def parse21(b, version):
    """AFFV2.1: rekordok ugyanott, de nincs fájllista; a végén 8 bájtos azonosítók táblája
    (a hangfájl .TAK1A fejlécében a 0xD8 eltoláson ugyanez az azonosító áll)."""
    rpos = None
    for p in range(REC0, len(b) - 8, 4):
        if u32(b, p) in RATES and u32(b, p + 4) == 0x19:
            rpos = p; break
    if rpos is None:
        raise ValueError('AFFV2.1: nem található a mintavételi frekvencia.')
    rate = u32(b, rpos)
    ids = []
    for n in range(1, 4096):
        p = rpos - 4 - 8 * n
        if p < REC0: break
        if u32(b, p) == n:
            ids = [b[p + 4 + 8 * k:p + 12 + 8 * k].hex() for k in range(n)]; break
    if not ids:
        raise ValueError('AFFV2.1: nem található a hangfájl-azonosítók táblája.')
    tracks = []
    for t in range(64):
        i = u32(b, HEAD0 + 4 * t)
        if i == 0xFFFFFFFF: continue
        clips, seen = [], set()
        while i != 0xFFFFFFFF and i not in seen and i < 1024:
            seen.add(i)
            o = REC0 + REC_SIZE * i
            if o + REC_SIZE > len(b): break
            fidx = u32(b, o + 0x58)
            clips.append({
                'record': i,
                'name': b[o + 4:o + 0x1C].split(b'\0')[0].decode('cp1252', 'replace'),
                'position': u32(b, o), 'source_start': u32(b, o + 0x5C), 'length': u32(b, o + 0x60),
                'gain_start': u32(b, o + 0x50) / UNITY, 'gain_end': u32(b, o + 0x54) / UNITY,
                'file': ('id:' + ids[fidx]) if fidx < len(ids) else None,
            })
            i = u32(b, o + 0x7C)
        tracks.append({'track': len(tracks) + 1, 'orig_track': t + 1, 'clips': clips})
    files = ['id:' + x for x in ids]
    return {'version': version, 'sample_rate': rate, 'folder': '', 'files': files, 'tracks': tracks}

# ---------------- TAK1A (régi Soundscape hangfájl)
import wave
TAK_AUDIO = 0x208

def tak_id(path):
    with open(path, 'rb') as f: h = f.read(0x100)
    if not h.startswith(b'TFFV') or len(h) < 0xE0: return None
    return h[0xD8:0xE0].hex()

def tak_to_wav(path, out):
    b = open(path, 'rb').read()
    rate = struct.unpack_from('<I', b, 0xEC)[0]
    if b[:7] == b'TFFV1.5':   # ATAK1A: a 0x206-on a hanganyag hossza bájtban, a hang 0x20A-tól
        start = 0x20A; n = struct.unpack_from('<I', b, 0x206)[0] // 2
    else:                     # TAK1A (TFFV1.4): a 0x10A-n a mintaszám, a hang 0x208-tól
        start = TAK_AUDIO; n = struct.unpack_from('<I', b, 0x10A)[0]
    avail = (len(b) - start) // 2
    if not (8000 <= rate <= 192000): raise ValueError('%s: hihetetlen mintavétel (%d)' % (os.path.basename(path), rate))
    if n == 0 or n > avail: n = avail
    w = wave.open(out, 'wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate)
    w.writeframes(b[start:start + 2 * n]); w.close()

# ---------------- Sydec Soundscape 1.x/3.x DAT-mentés fejléce (BUF V1.8)
# A soundscape_dat_restore.py kimenete: header_copy1.bin + a take-ek WAV-ban ugyanabban a mappában.
def _hw32(b, o):
    h, l = struct.unpack_from('<HH', b, o); return (h << 16) | l

def parse_buf(b):
    k = b.find(b'BUFV')
    version = b[k:b.index(b'\0', k)].decode('latin1')
    # take-hossz táblák: két nem csökkenő 32 bites sorozat (felső szó elöl), 1024 bájt távolságra
    def table(o):
        v = []
        while o + 4 <= len(b):
            x = _hw32(b, o)
            if x == 0: break
            v.append(x); o += 4
        return v
    lens = None
    for o in range(k, len(b) - 1100):
        a = [_hw32(b, o + 4 * j) for j in range(4)]
        if not (0 < a[0] <= a[1] <= a[2] <= a[3] < 1 << 28): continue
        A, B = table(o), table(o + 1024)
        if A and B and A == sorted(A) and B == sorted(B) and A[-1] <= B[0]:
            lens = A + B; tab = o; break
    if not lens:
        raise ValueError('BUF: nem található a take-hossz tábla.')
    N = len(lens)
    roff = next((o for o in range(k, tab) if all(x in (32000, 44100, 48000) for x in struct.unpack_from('<%dH' % N, b, o))), None)
    if roff is None:
        raise ValueError('BUF: nem található a mintavételi frekvencia tábla.')
    rates = struct.unpack_from('<%dH' % N, b, roff)
    doff = roff - 8 * N
    noff = None
    for gap in range(9):
        c = doff - 13 * N - gap
        recs = [b[c + 13 * i:c + 13 * i + 13] for i in range(N)]
        if all(33 <= r[0] < 127 and r[12] in (0, 32) and all(32 <= x < 127 or x == 0 for x in r) for r in recs):
            noff = c; break
    if noff is None:
        raise ValueError('BUF: nem található a take-nevek táblája.')
    names = [b[noff + 13 * i:noff + 13 * i + 13].split(b'\0')[0].decode('latin1').rstrip() for i in range(N)]
    # WAV-fájlnevek ugyanúgy, ahogy a soundscape_dat_restore.py elnevezi őket
    files, used = [], {}
    for i, n in enumerate(names):
        base = ''.join(ch if (ch.isascii() and (ch.isalnum() or ch in '_-')) else '_' for ch in n) or 'take'
        used[base] = used.get(base, 0) + 1
        files.append('%02d_%s%s.wav' % (i + 1, base, '_%d' % used[base] if used[base] > 1 else ''))
    # part-rekordok (36 bájt) és a 64 virtuális sáv lánckezdő indexei (16 bit, közvetlenül a BUFV után)
    def rec_ok(o):
        r = b[o:o + 36]
        return len(r) == 36 and 33 <= r[11] < 127 and all(32 <= x < 127 or x == 0 for x in r[11:24])
    pstart, prun = None, 0
    for o in range(k, k + 0x400):
        n_ = 0
        while rec_ok(o + 36 * n_): n_ += 1
        if n_ > prun: pstart, prun = o, n_
    hoff = b.index(b'\0', k) + 1 + 4
    heads = struct.unpack_from('<64H', b, hoff)
    tracks = []
    for vt, h in enumerate(heads):
        if h == 0xFFFF: continue
        clips, seen, i = [], set(), h
        while i != 0xFFFF and i < prun and i not in seen:
            seen.add(i)
            r = b[pstart + 36 * i:pstart + 36 * i + 36]
            tid = struct.unpack_from('<H', r, 24)[0]
            off, ln = struct.unpack_from('<II', r, 26)
            ok = tid < N and off + ln <= lens[tid]
            clips.append({'record': i, 'name': r[11:24].split(b'\0')[0].decode('latin1').strip(),
                          'position': struct.unpack_from('<I', r, 0)[0], 'source_start': off, 'length': ln,
                          'gain_start': struct.unpack_from('<H', r, 6)[0] / UNITY,
                          'gain_end': struct.unpack_from('<H', r, 8)[0] / UNITY,
                          'file': files[tid] if ok else None, 'output': r[4]})
            i = struct.unpack_from('<H', r, 34)[0]
        if clips:
            tracks.append({'track': vt + 1, 'clips': clips})
    import re as _re
    m = _re.search(rb'([A-Z0-9_\-]{1,8})\.[A-Z0-9]{1,3}\0', b[:k])
    return {'version': version, 'sample_rate': rates[0], 'folder': '', 'files': files, 'tracks': tracks,
            'out_stem': m.group(1).decode('latin1') if m else None}

def path_table(b):
    """AFFV2.8 könyvtár- és fájltábla: [nd] nd*(fajta, szülő, eltolás) [nf+1] nf*(2, szülő, eltolás) ... [n][n+1] stringek.
    Visszaadja a fájlok teljes útvonalát (a rekordok fájlindexe erre a listára mutat)."""
    start = len(b) - 16
    start -= (start - REC0) % 4
    for p in range(start, REC0, -4):
        nd = u32(b, p)
        if 0 < nd < 4096 and struct.unpack_from('<III', b, p + 4) == (0, 0xFFFFFFFF, 0):
            break
    else:
        return None
    dirs = [struct.unpack_from('<III', b, p + 4 + 12 * i) for i in range(nd)]
    r = p + 4 + 12 * nd
    nf = u32(b, r) - 1
    if not 0 <= nf < 100000:
        return None
    files = [struct.unpack_from('<III', b, r + 4 + 12 * i) for i in range(nf)]
    q0 = r + 4 + 12 * nf
    for q in range(q0, q0 + 32, 4):
        n = u32(b, q)
        if 0 < n < 1 << 20 and u32(b, q + 4) == n + 1:
            break
    else:
        return None
    blk = b[q + 8:q + 8 + n]
    at = lambda o: blk[o:blk.index(b'\0', o)].decode('cp1252', 'replace')
    def dpath(i):
        k, par, off = dirs[i]
        return (dpath(par) + '\\' if par != 0xFFFFFFFF else '') + at(off)
    return {'table_start': p, 'end': q + 8 + n,
            'paths': [dpath(par) + '\\' + at(off) for _, par, off in files]}

def parse(path):
    b = open(path, 'rb').read()
    if b'BUFV' in b[:0x200] and not b.startswith(b'AFFV'):
        return parse_buf(b)
    if not b.startswith(b'AFFV'):
        raise ValueError('Nem ARR fájl (hiányzik az AFFV fejléc). DAT-mentésből a soundscape_dat_restore.py '
                         'kimenetét (header_copy1.bin) add meg.')
    version = b[:7].decode('ascii', 'replace')
    if version in ('AFFV2.1', 'AFFV2.2'):   # 2.2: ugyanaz a rekordszerkezet, ATAK1A hangfájlokkal
        return parse21(b, version)
    if version != 'AFFV2.8':
        raise ValueError('Ez a fájl %s verziójú; az AFFV2.8, AFFV2.2 és AFFV2.1 formátumot ismerem. '
                         'Más verzióhoz mintafájlok kellenek.' % version)
    heads = []
    for i in range(64):
        v = u32(b, HEAD0 + 4 * i)
        heads.append(v)
    tab = path_table(b)
    if tab:
        rate = read_rate(b, tab['end'])
        nrec = (tab['table_start'] - REC0) // REC_SIZE
        files = tab['paths']
        tracks = []
        for t, h in enumerate(heads):
            if h == 0xFFFFFFFF:
                continue
            clips, seen, i = [], set(), h
            while i != 0xFFFFFFFF and i not in seen and i < nrec:
                seen.add(i)
                o = REC0 + REC_SIZE * i
                fidx = u32(b, o + 0x58)
                clips.append({'record': i, 'name': b[o + 4:o + 0x1C].split(b'\0')[0].decode('cp1252', 'replace'),
                              'position': u32(b, o), 'source_start': u32(b, o + 0x5C), 'length': u32(b, o + 0x60),
                              'gain_start': u32(b, o + 0x50) / UNITY, 'gain_end': u32(b, o + 0x54) / UNITY,
                              'file': files[fidx] if fidx < len(files) else None})
                i = u32(b, o + 0x7C)
            tracks.append({'track': t + 1, 'clips': clips})
        return {'version': version, 'sample_rate': rate, 'folder': '', 'files': files, 'tracks': tracks}
    strings, send = read_strings(b, REC0)
    rate = read_rate(b, send)
    items = strings[1:-1] if len(strings) >= 2 else []
    audio_ext = ('.wav', '.bwf', '.aif', '.aiff')
    has_folder = bool(items) and not items[0].lower().endswith(audio_ext)
    folder = (strings[0] + '/' + items[0]) if has_folder else (strings[0] if strings else '')
    files = items[1:] if has_folder else items
    tracks = []
    for t, h in enumerate(heads):
        if h == 0xFFFFFFFF:
            continue
        clips, seen, i = [], set(), h
        while i != 0xFFFFFFFF and i not in seen and REC0 + REC_SIZE * (i + 1) <= len(b):
            seen.add(i)
            o = REC0 + REC_SIZE * i
            name = b[o + 4:o + 0x1C].split(b'\0')[0].decode('cp1252', 'replace')
            fidx = u32(b, o + 0x58)
            clips.append({
                'record': i,
                'name': name,
                'position': u32(b, o + 0x00),
                'source_start': u32(b, o + 0x5C),
                'length': u32(b, o + 0x60),
                'gain_start': u32(b, o + 0x50) / UNITY,
                'gain_end': u32(b, o + 0x54) / UNITY,
                'file': files[fidx] if fidx < len(files) else None,
            })
            i = u32(b, o + 0x7C)
        tracks.append({'track': t + 1, 'clips': clips})
    return {'version': version, 'sample_rate': rate, 'folder': folder, 'files': files, 'tracks': tracks}



CONTENT = 'Content-3b03'

def ser(pr):
    h = b'\x4c\x20' + struct.pack('<H', len(pr))
    for pid, fmt, v in pr: h += struct.pack('<HHH', pid, fmt, len(v))
    return h + b''.join(v for _, _, v in pr)

def patch(data, **kw):
    """pid(hex-string kulcs, pl. p4401) -> új érték"""
    ch = {int(k[1:], 16): v for k, v in kw.items()}
    pr = [(p, f, ch.pop(p, v)) for p, f, v in props(data)]
    assert not ch, 'ismeretlen pid: %s' % [hex(x) for x in ch]
    return ser(pr)

def get(data, pid):
    return {p: v for p, _, v in props(data)}[pid]

def u16z(s): return (s + '\0').encode('utf-16le')

def idx_local(n):
    return struct.pack('<III', n, n, 0xFFFFFFFF) + b''.join(struct.pack('<I', i) for i in range(n))

def idx_keyed(keys, keypid, keysize):
    # kulcsos index fejléce 15 bájt: [db][db][első szabad][kulcs-pid u16][kulcsméret u8].
    # Korábban egy fölösleges 0 bájt is bekerült, ettől minden bejegyzés 1 bájttal elcsúszott,
    # és a beolvasó nem találta a mobokat ("No Composition Tracks found").
    h = struct.pack('<IIIHB', len(keys), len(keys), 0xFFFFFFFF, keypid, keysize)
    return h + b''.join(struct.pack('<II', i, 1) + k for i, k in enumerate(keys))

def timestamp(t):
    g = time.gmtime(t)
    return struct.pack('<HBBBBBB', g.tm_year, g.tm_mon, g.tm_mday, g.tm_hour, g.tm_min, g.tm_sec, 0)

def find(root, path):
    n = root
    for part in path.strip('/').split('/'):
        n = next(c for c in n.children if c.name == part)
    return n

def child(n, name):
    return next(c for c in n.children if c.name == name)

def setprops(n, **kw):
    child(n, 'properties').data = patch(child(n, 'properties').data, **kw)

def rename_clone(n, name):
    c = copy.deepcopy(n); c.name = name; return c

def ramp_points(g0, g1, length, n=32):
    pts = []
    for i in range(n):
        t = int(round(i * length / (n - 1))) if i < n - 1 else length
        if g1 <= g0 and g1 == 0:      # fade-out
            v = int(g0 * (1 - t / length)) if i < n - 1 else 0
        else:                         # fade-in / általános lineáris
            v = int(g1 * t / length) if g0 == 0 else int(g0 + (g1 - g0) * t / length)
            if i == n - 1: v = g1
        pts.append((t, v))
    return pts

def build_aaf(model, template, wav, url_folder=None, now=None, seed=None):
    """model: arr_reader.parse() kimenete; wav: {fájlindex: (summary, nsamples)}"""
    rnd = random.Random(seed)
    now = now or time.time()
    rate = model['sample_rate']
    ts = timestamp(now)
    root = load_nodes(template)
    content = find(root, '/Header-2/' + CONTENT)
    # sablon-részfák a sablon tartalmából
    tpl_src = child(content, 'Mobs-1901{0}')
    tpl_comp = child(content, 'Mobs-1901{2}')
    tpl_master = child(content, 'Mobs-1901{3}')
    tpl_op = child(child(child(child(tpl_comp, 'Slots-4403{0}'), 'Segment-4803'), 'Components-1001{1}'), '') if False else None
    comp_slot0 = child(tpl_comp, 'Slots-4403{0}')
    seg0 = child(comp_slot0, 'Segment-4803')
    tpl_filler = child(seg0, 'Components-1001{0}')
    tpl_opgrp = child(seg0, 'Components-1001{1}')
    tpl_tc = child(tpl_comp, 'Slots-4403{2}')
    comp_props = child(tpl_comp, 'properties').data

    prefix = bytes.fromhex('060a2b340101010101010f0013000000')
    tail = bytes.fromhex('060e2b347f7f2a80')
    r4 = bytes(rnd.getrandbits(8) for _ in range(4)); r3 = bytes(rnd.getrandbits(8) for _ in range(3))
    ctr = [0]
    def new_id():
        # Korábban csak k & 255 került az azonosítóba, így 256 mob felett ismétlődtek a MobID-k
        # (ettől omlott össze a Soundscape és hibázott a Nuendo). A felső bitek most az r4-be kerülnek.
        k = ctr[0]; ctr[0] += 1
        hi = (int.from_bytes(r4, 'big') + (k >> 8)) & 0xFFFFFFFF
        return prefix + hi.to_bytes(4, 'big') + bytes([k & 255]) + r3 + tail

    # új Content: üres, a sablon Content gyökér tulajdonságaival
    new_content = Node(content.name, content.typ, content.clsid)
    nodes = []   # (id, Node)
    # --- forrás mobok
    used = []
    for t in model['tracks']:
        for c in t['clips']:
            if c['file_index'] not in used: used.append(c['file_index'])
    files = [model['files'][i] for i in used]
    wav = {k: wav[i] for k, i in enumerate(used)}  # (summary, nsamples[, url])
    remap = {i: k for k, i in enumerate(used)}
    folder = url_folder if url_folder is not None else model['folder'].replace('\\', '/')
    src_ids = []
    for i, fname in enumerate(files):
        mid = new_id(); src_ids.append(mid)
        summary, nsamp = wav[i][0], wav[i][1]
        m = copy.deepcopy(tpl_src)
        setprops(m, p4401=mid, p4404=ts, p4405=ts)
        ed = child(m, 'EssenceDescription-4701')
        ed.data = b''
        edp = child(ed, 'properties')
        edp.data = patch(edp.data, p3801=summary, p3002=struct.pack('<Q', nsamp), p3001=struct.pack('<ii', rate, 1))
        loc = child(child(ed, 'Locator-2f01{0}'), 'properties')
        url = wav[i][2] if len(wav[i]) > 2 and wav[i][2] else 'file:///' + folder.rstrip('/') + '/' + urllib.parse.quote(fname)
        loc.data = patch(loc.data, p4001=u16z(url))
        sl = child(m, 'Slots-4403{0}')
        setprops(sl, p4b01=struct.pack('<ii', rate, 1))
        setprops(child(sl, 'Segment-4803'), p0202=struct.pack('<Q', nsamp))
        nodes.append(m)
    # --- master mobok (klipenként)
    clips = [(t['track'], c) for t in model['tracks'] for c in t['clips']]
    master_ids = []
    masters = []
    comp_id = None
    # a komp-mob azonosítóját a források után kapja
    comp_id = new_id()
    for tr, c in clips:
        mid = new_id(); master_ids.append(mid); c['_master'] = len(master_ids) - 1
        m = copy.deepcopy(tpl_master)
        fi = remap[c['file_index']]
        setprops(m, p4401=mid, p4404=ts, p4405=ts, p4402=u16z(c['name']))
        sl = child(m, 'Slots-4403{0}')
        setprops(sl, p4b01=struct.pack('<ii', rate, 1))
        setprops(child(sl, 'Segment-4803'), p1101=src_ids[fi], p0202=struct.pack('<Q', wav[fi][1]))
        masters.append(m)
    # --- kompozíció mob
    cm = Node('Mobs-1901{%x}' % len(files), tpl_comp.typ, tpl_comp.clsid)
    cm.children = []
    cprops = Node('properties', 2, data=patch(comp_props, p4401=comp_id, p4404=ts, p4405=ts))
    cm.children.append(cprops)
    slots = []
    ci = 0
    for ti, t in enumerate(model['tracks']):
        sl = Node('Slots-4403{%x}' % ti, comp_slot0.typ, comp_slot0.clsid)
        sl.children.append(Node('properties', 2, data=patch(child(comp_slot0, 'properties').data,
            p4804=struct.pack('<I', t['track']), p4801=struct.pack('<I', 2 + t['track']), p4b01=struct.pack('<ii', rate, 1))))
        seg = Node('Segment-4803', seg0.typ, seg0.clsid)
        comps = []; cursor = 0
        for c in sorted(t['clips'], key=lambda c: c['position']):
            if c['position'] > cursor:
                f = copy.deepcopy(tpl_filler); f.name = 'Components-1001{%x}' % len(comps)
                setprops(f, p0202=struct.pack('<Q', c['position'] - cursor)); comps.append(f); cursor = c['position']
            L = c['length']
            op = copy.deepcopy(tpl_opgrp); op.name = 'Components-1001{%x}' % len(comps)
            setprops(op, p0202=struct.pack('<Q', L))
            iss = child(op, 'InputSegments-b02{0}')
            setprops(iss, p1201=struct.pack('<Q', c['source_start']), p1101=master_ids[c['_master']], p0202=struct.pack('<Q', L))
            pa = child(op, 'Parameters-b03{0}')
            g0 = int(round(c['gain_start'] * 32768)); g1 = int(round(c['gain_end'] * 32768))
            pts = [(0, g0), (L, g1)] if g0 == g1 else ramp_points(g0, g1, L)
            pl_tpl = child(pa, 'PointList-4e02{0}')
            pl_idx_name = 'PointList-4e02 index'
            pa.children = [x for x in pa.children if not x.name.startswith('PointList-4e02')]
            for k, (tt, vv) in enumerate(pts):
                p = copy.deepcopy(pl_tpl); p.name = 'PointList-4e02{%x}' % k
                pp = child(p, 'properties')
                v = child_prop(pp.data, 0x1a02); pp.data = patch(pp.data, p1a02=v[:-8] + struct.pack('<ii', vv, 32768), p1a03=struct.pack('<ii', tt, L))
                pa.children.append(p)
            pa.children.append(Node('PointList-4e02 index', 2, data=idx_local(len(pts))))
            comps.append(op); cursor += L; ci += 1
        for k, cnode in enumerate(comps): seg.children.append(cnode)
        seg.children.append(Node('Components-1001 index', 2, data=idx_local(len(comps))))
        seg.children.append(Node('properties', 2, data=patch(child(seg0, 'properties').data, p0202=struct.pack('<Q', cursor))))
        sl.children.append(seg); slots.append(sl)
    tc = copy.deepcopy(tpl_tc); tc.name = 'Slots-4403{%x}' % len(slots); slots.append(tc)
    cm.children += slots
    cm.children.append(Node('Slots-4403 index', 2, data=idx_local(len(slots))))
    # --- összeállítás
    ordered = nodes + [cm] + masters
    all_ids = src_ids + [comp_id] + master_ids
    for k, n in enumerate(ordered): n.name = 'Mobs-1901{%x}' % k
    new_content.children = list(ordered)
    new_content.children.append(Node('Mobs-1901 index', 2, data=idx_keyed(all_ids, 0x4401, 32)))
    # a sablonból átvett egyéb Content-elemek (properties)
    for c in content.children:
        if not c.name.startswith('Mobs-1901'): new_content.children.append(c)
    hdr = find(root, '/Header-2')
    hdr.children = [new_content if c.name == CONTENT else c for c in hdr.children]
    # nyilvántartások
    setprops(hdr, p3b02=ts)
    ident = find(root, '/Header-2/Identifi-ionList-3b06{0}')
    setprops(ident, p3c06=ts, p3c09=bytes(rnd.getrandbits(8) for _ in range(16)))
    return root

def child_prop(data, pid): return get(data, pid)

def wav_info(path):
    d = open(path, 'rb').read(1 << 16)
    assert d[:4] == b'RIFF' and d[8:12] == b'WAVE'
    o = 12; fmt = None
    while o + 8 <= len(d):
        cid = d[o:o + 4]; sz = struct.unpack_from('<I', d, o + 4)[0]
        if cid == b'fmt ': fmt = struct.unpack_from('<HHIIHH', d, o + 8)
        if cid == b'data':
            summary = d[:o + 8]; ba = fmt[4]
            return summary, sz // ba, fmt[2], fmt[1]
        o += 8 + sz + (sz & 1)
    raise ValueError('nincs data chunk')

TEMPLATE_B64 = (
    "eNrtXQdgHMXV3t27U7NsyxU3bLliG9uoW+69F4xtbDqWJdkYVyy50I3phNB7C72ThBAIoQUIJQQChBISQk8ILQFCqIGE/83s293Z"
    "uS0zq12d548Wxm9udLcz39Q377158/xznd665s5eb+uG3l4zNC2vw55VKUPXJ2pp7b/fF2t5mvnsCUHHOKUlmjYDCPxE+x4ekjQL"
    "422POo/W9rQ9bU/b0/a0PW1P29P2tD1tT9vT9vxPPIu1jfBfs1YKu/kNQDdrR0r9vruWsff8RC5wwyV33XVOn5c67VhSoNX0L0jT"
    "L+2Y+PIbd16p77jg+u/Ldr6upyBp8jmmNGET5LgR/m0E2qytAdokmb+hP2a45RD8Y+Vr0Ukg1JiOf1sAOTZrdfB5jVZPS7AR6qGO"
    "1sNIrTw0/wGarpN8F2c07Q2ApOt6+8EoRzHydN0rf7acceAP28/z+Z8GDXAA/m2atg7QNsF/0yHvVVCCDRCsemiCOqjUjoZwrE/+"
    "IwDxGYDyU4gXaCZ+fRfHD02lnYJ/W+SR/0htDGAu98XMPqXY/kUQz0f8xi6On6QdGIq/TBg/qU8iJyxUBD+ZK5aH4C+lI6EBPm8P"
    "zH8IzDyy+ZNJcZLU+CuHkni3xiiQxlp5t1dk/HWDtK0x9r9ioF0gdFCk/5F5sj7m+Yc8JYrgJ3PlklD8laL47f7fWRH8pL8eGoq/"
    "Qhh/R6BkTHVVBD8Zp/uG4q8S7v+dgO5Gy6IG/hKB9TfJ9YeMk1Ol1p8K39kY1h/950DHQOipyPqzG933yPG/1QHr7zDyHkDaWxH8"
    "PWm/k8M/OqD9ewFdBqFvDvEPktj/DSVpMa6/u9NxqGn9FJl/SD+tw79VtIlA2p62p+1pe9qetqftaXvanran7Wl72p625///U0Il"
    "NrrWy5JY4Oe+1udFICHaoq2mkiEvGVHLnvmlGa29thOkmMXwr661g39LwKaA/JsH/5ZqxkBNS6WJjpEKVfS0Tv7PI1YE9LOuG9NB"
    "nGEq8b1EWC3Kf6imD9RQx+nKP1938p8Jea2DvKdT8U09iHLWgEinGfLfzAjYPB9Dc2wXMtAYmnm8gkeoMelszrT8RbTkhdpYrRfo"
    "4A3QBbD1p/uJuMiT8W3/ftbnafBjIoeuT6D1hep/kK5BjbP1D4dVUppTO/oMWr+NUJx6+HcOxOfQIm+gxVxFMTd4529VONa/ncTl"
    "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"
    "C/zyd05TN0U+/8IjdI3LAonxNztS+5cKtv8MMLttRuUnMX5YR9WvG6g4UMwhnP/8Pypg/u8vWL45WLLNvoaYYutPfy7/AYL5702Z"
    "6iMCjtaL3d/B4x8omL/pGGszHkvw2kEK8I/Z409Pu09Xt8b5ccqZubdxdJLs0rLz4+Hzf76Wxb+TjPWusZzf9/GfwNewa13oks1X"
    "8yVqZf3DIK5/sp8XUPtHv8Ox4fbXRA+gZ7LX33x2/xp8CXrL9GeQWuyRf0H2+csI97f4zP88Qp1NL4jd/8pgrv0Ge7afl5B4PAYs"
    "v2On7t7U7O5Ot53ZlrrTbSc+1e5029nsaHe67aSyyp1uO18sd6fbTqoq3Om2s6px7nTbiVCeO912TjPWnW47DdnNnW4fLu3hTred"
    "KAx0p9uHjwe50+1DqYPd6fZlb0Pd6fYlYD3d6fblVMPc6falUN3d6fZlIAPc6fYlDSPc6bYycqQ73VayjXKn28q2tDvdFoJm3On2"
    "5niIO902wt7DnW4bY/dyp9tGL5XudNt4qcadbhsd7eVOt41l+rjTbSOCMnf6OCu91p0+3kof406faKX3dqdPygvXP6Xnefq/Y6Qb"
    "+QvocF6L/vdi5d87aCnv/Iv17PznxG//AHHv/Nvr2f7fF1EjtZjtj/R5Wf6nMmlv/0+L5eVwPv4HUz72tXzLG0w62yJpJp2tKWt9"
    "4hEkZv8gfP9hLSc/G8f7f1uH6rRge54E7j+Zn8W4Um2UHnx+rOX+j9N6LPaDEe2nxvv7T5Dbf8PpEi2TbT/Eehv0vz8thvMfsLsB"
    "fiXb/4ZLfm85BQvRVkv5v8jo3v732Jzj8382nms/e8lZhryeKeXlXcUJ+C9Z5OF/DHY3hTHtH0PPDy3K8n9H8y+Kxf+dT/vxCHU2"
    "vUii/SLfnzXJmf+8LteT8D+6D3S7knTW+Rcjlvrzmb/4HCLPXyVR62+y9Tn4cJG//GZEsP+0+cHtI7okhMsvOi/QvfwHFep+9z/G"
    "Ib/mc2jB/WcR/fcs8G6/uO9ADq9/qhL10B/ovP82U3QleQuWwPk1kuohvzB4/be7hmPjf+gR73S24C7Frt9NaPVUT+tBggfm5Gcu"
    "+YnuIz8xvOVnWioB+ZkY/8rLz3Tmc7BwK3n+tTi7/QwyO+vu9tubkXySSSw2+4V2PoLfdKv4Pxuqtdey/H/nu63Fbf8X6zRpEXS4"
    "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"
    "1l8Hrv+kMy0cv7FzL97tvwjL35kvv0j/l6nxFtpeZPf/rlmuKsxO6u+H059/IFprfhFnu3ytff7ErK08Sf2me/3vm7X+d4dqbaQK"
    "XLL6m5Mi0Us24BAL4QIybi7AcvFuNsgWexbwX//nCq3/hT7rv+1Jjvfd4++rJxJH4DX+FmOLdOT6byYTYf03R2MCIy98/HXlyy8y"
    "/tzurVph/PnbD0OPyPMfP6b1Ttrfdi/SeIpqv1nrMf4Ow5svLe57CzqmaEKv4xuoPcAq2/bKspAJGZl57pFp+SfjR2YM9lucBUWe"
    "1/ptWXFGPEDktX5Pd63ftk9P/hZK7/7rvosydMX2Gv+HI/5O3PjJywjxbzLzU4vnhaDxn8eXPy/m+kt6/Kf5QwDs+Dd33+z+OcX1"
    "1pTE/rmrh/1Pg+1OsRnHWOjYzPcfm3XUrDRu+7OUz/ppe4DlrZBbal8swL9OxRbpwvW//IzE+iM4LgL7TwG/BeG3HEH2h31Nz0ue"
    "a0uBqP1hrej5j6jtn/Zpf9vTL5Q14zbO5N0pxm5/uNQ1f5c4JRGbv53ror1aPuYdWJD8oRvXfwsysdnvJyp/sPaPvfjy5wnJ773c"
    "ySW2DniVv6/PiZzCoFFHloMIPIj/+ata7/NXBR7jjT25yGtNoulDWsQ/sePPVTIj4fMbMY+/3bj+Wygy/sTmt0THn8V/9eHLLzL+"
    "3O4GW4H/Cpu/bR/wvD4tfv1ZTP3nIKz/Hlz9F4n1HzLjmXept4IMLej8Une+/HmR+n/C55f8+JexQvxLvg//4vS6dtnnJ/z7l/SM"
    "6tX/Z7v6v+GUxEjg/JgW//nLFdh/enL9p51Y/w93dxfjGPCq/4M075M0xUYr6X9ikt/35uq/ONNC+4mE5Pd8/S901b99JwlvjxCn"
    "/UGs/d/Sv5Vy9d8+I73+Jt4K4forRxPewUhU/xN7/XM7T61DKjb+zX+ej1D/fPlXYfn7c/2nQyby/imxfuTVf+a7+o99xw6vz4hP"
    "f9HC9Su4/9t39fD69Lj157GVv0Hz1mR1MlpZfhyL/N2+E4nX57Zcf+uT/3hX/vYdS7w8Mbr8UAq/fTEMr09ruf5MiP9xJLndjFaS"
    "P7Ww/8/2vhiE38/Es3+JgX8Orn9Hkrqb0UryhxaWf5mr/Pbdbvx+OIn9byz1f4BTfpcpc0+jVfYvLS6/e/21L1Lh5bHxyV+TW39d"
    "ks3eRqL7l9jK756/bV92vDyu5fI3IftR2zcevx9JZv8RQ/2tcJXf9vnH88PJ8r+S/p/KqP+ne7L8Pw3ReP9PBuP5V0MLEsuTC3nc"
    "9s7Ez85aajm9jdpmuP+6mPqEaKQCc9PxvPvvBPZKOp3yf1lke1zx+t1UvDM1+1fEkHgr6qWnwpvXQP4NfnpK3qeM2zGLu/AR78Ag"
    "8r9SWtv9qLda1vO9wdyMREqTzZpMQySrKbN4JN1+rKIdwbRiQc/LAcpr/g2yMEj/75t954qX/Sp/C6SpfzLvfHR6tWQBvPL3sZ81"
    "PPOfz7gjidCGVvuV0fY7xzVyDEYAmqa3IDgGOczntPWZZR3CWjb4u46QN+ybQVf3pbjeE/SmqFfAWPW3iNbf1e6b/8z6yXD1lcd9"
    "zuc+F3CfC63P5JpR0xEiUZNvgZllGr2VkliVsH+bAnV3OPy9iSJs8PnWUsomsf6e2L+aXmlIvfp9Yym1hNmEdd5IvcS769v5tn/t"
    "WvP3UDp/78yav3sJz98LocTWRaizUejonK/biOfrHI+d5vRn9pet1A8PWYKaPf6yGH36eP3N8aDtMwfncXMwX8QW3D3E1l8PWn8L"
    "s+qvs2/9ET+IZIwtRFWFkzIfRedkIzMFrZa8/rbI7iM+2PM57NZLGMz1GDj/xfyb9nHSXQZWaSfdxZvMtdPdPEvGTnfbNi5y0l02"
    "Bnl2utsT5Cgn3e3Z2U53ywoPsNPdOrwCO513+Genu2+etNI573ELnHRX/ezhpKfdDmztdFd55tnp7nobaqe7663QTnfXwxQ73V0P"
    "K+10dz0U2enuemjnpLvKb/mZ5m1Eap10Vz30cdIz7inKSnfjnWSnpznto5We4azqrHQ3rmI73V1+y880fyZmrJ3uLs9oO92d73g7"
    "3Z1vBzvdna/lr5o/mDDISXfV26FOuuv9I+x0d3kG2Onu8lj+sHmD7sFOuivfTk66q/yldrq7fmbY6e7yHGinu8tj+c/mDUyHOOmu"
    "8ox00l3vGW6nu/O1/HDzPFzKSXfh2stJd73nIDvdjbfSTnfn29tOd+NdbqVzNlRdnXTX97vZ6e58q+10d7797HR3vpOtdM52ZKKd"
    "7n7PIXa6+z1LrHTOGmB/O939/u52uvv9U610Tpe8m53u/n6dlc7pPmfZ6e7v11jpnK6uzE5PcadZrHT3eyy/+7zOZqGVzulCplvp"
    "nI5hnJXOye6HWemcTN3yN8/LuiusdE4GfbCVzsl2q6x0TmY6wUrnZJE9rHROxtfLSudkZz2tdE4mZfnR52U9M610TgYz20rnZBvz"
    "Hf/3Lg6m3E53s7rLrHRuj7a7dR8ilz7GuieGe89A+/5bd/oKTOe5yf2c+x6MSKdZyPm3FNjqDAE+eizctiHij0ULFPKR71RJ7b/1"
    "3oRbTcG/wzWD/nv9yesOfKPDi5123KKtKOg6cSPLdZYG7vnEv+mV/yia/yjtBi7/aYjM9NrZHPJmuW+33H+Adf+Q3tu+f4ivQIuv"
    "5oFx+A2K/zzT8hVYTGvnqfma1RCF136wO5gF3zgUqKX62EZjm2gvaaD7VcuXKjFRKAd5w6FggV8BPqO2QyiDGjqU0gWwq90EdXco"
    "07fM6+T43aZX+5nlv8gqv5Fs+avt8o+B/6oiYQis/1Tr1n9V3PWfbv36r4qz/jOtW/+Vcdd/XuvXf2UM9X8Blt/I6fwzA/5iXkPS"
    "ENACXuW/xCp/zuefcAyB9Z/T+SeG+s/5/NPC+s/p/BND/ed8/olW/2dg+Y+35h8jF/PPInTEv4UqRfeGXNd5HGzyKv9ZVvmNZMsf"
    "Pv+EYwis/1Tr1n9V3PWfbv36l8WQC/+Hk4X8r8rdP0AEgFMV8f9IynlwAv73pyuCf7qA//0k/c/OjOB/fqWA/++5OfQ/O1/C/+wS"
    "If/zcv5HiWByjiL9jyi59o7R/y4RBhNB4jxF8C+gfizin38WKIKftP0+OZx/9mH8z4vNPzW+bTFCM5XgF+smJhXuHyDK8B0x3j9A"
    "lPdLqG2GGv1v35jnH5LvvlQqrwb+5QL8T5Ljj/AekyTX/7qA9X8l1PKvoc73y+H4O0hi/Se2SsfE2P9Iex6APJ0K/e8gofEnx/8c"
    "gnsaFfAfInT/ifz6f7Ai+FfkeP1fKb3+l8PdIv73X7wDtXwY2tHJzj+B8pdM68pfKuOWv+S1vvylMgb51wbTc0as+tc5UPJp8Jtl"
    "PuUmKVa5Zc+P8OU/3Cq/kUz5+X4Ttex+5d9plT+Vm/pnextxa1Vh79bEyn+cVf5069e/TNn9yn+UVf5JyZR/X5zZHc0k63ROrj95"
    "lX+zVf7J8ZWflHylfc4ovjEcOP9MSa78cY3hwPpf1Lr1z+o+Yqn/fVqv/qOU3a/8W63yr0iu/GQFroXgbgGSKocjsP/UtU75yyKW"
    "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"
    "28Bmy2PJKkVQjMZ2XELPDTfjPYxViO3D/GIjf8RIm+YVUQUENVUgRgDrn+m4dsTSi2llH3/88B3i5W/p+lexS6x/Dxjh69/PPzfX"
    "v7n7LpzXJ+S9ZI3s7LFGanSVXGm0zeVtq+T/h9Wibf7//zP/j4w0/xvu1v7YkGpB+vteO7WeWqoXect8Xt5mtp3ThLK/L02bvy/O"
    "i/b7qQXm73sWR/v9ymLz94M7R/v9SSXm7yt6RPv9DV3N30/sG+33j/cwfz93ULTfv9fH/P3y4dF+X9Df/H19WbTfDx1s/n5jTbTf"
    "zx1m/v6Y8dF+v3ak+fvTpkb7/Znl5u8vnB3t93dUm7+/ZmG03z87xvz9HUuj/f6TCebv7zsg2u9Lppq/f2JFtN+XzzR//+KqaL9f"
    "PNf8/Zvrov2+aaH5+482R/v9BYvN33+9Pdrv715m/j59vOfvs1dB83p7TcvWWTfhysI+KQzW+qejTZEM/10wncpss9Y/YzpZv81V"
    "0DANiPIdiwyRVU7zXOdGMeucOP+S8nmba9f0P8m/eLdcCbacWEvVMSL1cp+a3suDP2lrP3Xar6yt/ZRuv/JE2m9kW/vF3H4VPjVd"
    "0dZ+SrdfZVv7Kd1+VR7tV4iB6v+nl1qQwhY6PeB7bIMaAd9j2eBUwPdYtisd8D12ec8EfI9dRvICvsdOV/kB32OHRUHA97yq39Rf"
    "9BwL1mbEvGMlbeVysGIQ1YnNLy3UCseT3lIwnljL5MO/hVreeNqXaHqa/pui6Qb8O0TTxxPrqHu/XHvn2PeWzvrVz4fNu+2VyyvM"
    "c7RLQMI3j9q2LqcWDsSL/TDUI9DKcrY27oeYEZTZwawF2pscu9clVJa7ie7lzNyI+dB8em55CbXqWEMtbJdQKwvTqppIgFdTq91S"
    "8EtUCtYS20EGTKTBDZgyA4226iQt3+Mav/la/jgy22TGkdkmPW4AlCk1jsxCeeMqiEXzODo70b+ae9vpaIVsyk5NC/mR9I5v0yLE"
    "sl+xZijzL5XUnK8BU9dQfddIfMd8aoTlfLeGmSHmzAksf75mnlU1R2CaTr7pcZkhJi1Amo+0EGlqCLP/18FieQAkD9A62yczvDGW"
    "05uqG+nJjUYq0Q+VH7yCt/V2Ojma/OGrQ8zf7/6DaL/vUW/+fti50X4/drX5+5qLo/3+gLXm76deGe33R280f7/wumi/v7LJ/P2B"
    "t0T7/YPbzN+v/km03795tPn75ruj/Z7K7neYv/X4fSkGXn6UQrs4spDkUYNYTSvAtbIIbeaJZJ0ceCeHzMmBeyIpJwfLid6VTPpE"
    "8t2N3hGqaeQAOZFkkwPOZMCRA81EMk0OMJPD3/1acH7CWFhB7CQXUvvD+WS2X4QG483MzFAFI8480pYh3NX1J6878I0OYFF/i6l6"
    "6+9h2Ss5fzLn14Tf1nL+kWUPrAYW5x9j4d/ajSXWqu0qiOeWdlR/z5Q/25SWrPHOjL4BVkRi5O/mS63vUF6OoOEtKeWh+uvPRMYP"
    "fXZ2jf578tvs3xsY2PHX1v/Z/mM1dEpEqoUV/D/Q/+Whtrz/t2T9iqr/tdbPqPpfa/2Oqv+1+Ieo+l+Lf4mq/7X4p6j6X4t/i6r/"
    "tfjHqPpfi3+Nqv+19GdR9b+W/i6q/tfSH0bV/1r6y6j6X0t/GlX/a+lvo+p/Lf1xVP2vpb+Oqv+19OdR9b+W/j6q/teyH4iq/7Xs"
    "F3z0v8L2E1H3f5b9RtT9n2U/EnX/Z9mvRN3/WfYzUfd/lv1O1P2fZT8Udf9n2S9F3f9Z9lOR939a2/5Pbf53QrdA/re8bf/XAv6X"
    "Pf/H939h/w0lFVybTcO7MjbS83cWHvOWOSrXfq9HHIVH+51s/U+a6n+iaYF0KU0Qb3+649qebfanbfanbfanbfanbfanCtiftumf"
    "2vRPbfqntv1HdP1TRdv+o03/9D+sf6ps0z+16Z/a9E9t+qc2/VOb/qlN/9Smf2rTP7Xpn/6H9E9Vbfs/5fRPOy7fa5fVPxlYIxLt"
    "320nvNPoRk8YdKN9mZVf9HQy/6LUgc27+I46/kXwO96qbgaX5e+nHPybqH8u0wNmM3XgLHeHLtwYoJO+0xgwhnZccP33ZTtf1y1K"
    "nKWehH9b5JH/SDh/czT0/GMF8gf/rjR/sktYSU93kAuYzFolF4145c+WMy781iOCfxXeOReMv1wYP3Cm1BN9gyL4D9OI19Uw/GWi"
    "+DUr71WK4D8c0g4PwV9K129ySmd7YP5DYDKRzX8dvRjHfKbRk1vEw5SfV91K2hdrfVpjFI4/8qzB+td38fo/AtJWSOEn1xH54rfr"
    "f10O8W+VmH/J3HtGjPMPkfAQt//rFRl/JIcDY15/yCjdqAj+LZC2fyj+GmH8xCPQURCOUAQ/kaiuCcVfJbz+bKA4NFpyFfCT+6AO"
    "DcVfLb3+blEE/9GU/4+f/9imCH6Cqz4Uf6U0/iMVwX+8wPhPkv86AdJ+Icl/VAXwX88TWRLU9LGK8F9nCvEfwuNPPwYoadPjFOl/"
    "pwrtf8ql+I8TUEupAv7TBdafJMcfaAK0SZLjr1qA/78gh+PvTAn+/1dC8hfh9V8/D/M+WZH+d3bM699pQM+CcKoi+M8V4v/E558T"
    "cT4/XRH856O8LM79H3l+oAj+C4Xwy/O/P1QE/8VC4198/0vm0nMgnK0I/ksZ+Z8//tHS/f9cRfBfDmlrY9z/W3mfrwh+sCTQVofi"
    "rxVu/1OAXgHhQkXw/0io/cdI9/+LFcF/jZD8o04Y/0VAL4NwqSL4rxPq/yul2/9yRfDfIIS/Xnj+uwTo9RCuVAT/TULy7wbp9v+R"
    "IvhvEeL/G4Xb/yqg10K4RhH8twnhXyXd/tcpgv8Owf2fyA5gACC+mtiVQLhBEfw/EbS/KBfEb+V9kyL47xTi/8uFdsCAX7sR6K0Q"
    "blEE/11C+79yIQmQ1f63Q/w2RfDfLbD+Jyl/JbqPT3Q5+WuA/YlG9Hl/gnCnIvqPJyFtZ8zyf9Knf6pI/3tU0+yL6uPQ//wYKJnT"
    "f6YI/sfQViZX4+8Jaf1Hue9umOgfCS8xF2r6ntyMP2n8v4tZ/0jm03tRp6tC//ttjvvfM5C2h6T+bYyA/u0+Reb/59FeTmb81QSM"
    "v3/opv7tEUXwvw9p22Mcfw8AJTrNhxQZfy+grWCc6z95HlYE/0tC+MX1bw8CfRzCo4rg/4MQ/1Mp3f6PKYL/j/HaX+q/BvoUhCcU"
    "wf+qkPy1Wrr9f6MI/teExr+w/lUj+ynC0/1WEfxvQNq2+PSvNv/zjCL43xLSv4nrH58G+hyEZxXB/46m2bnkgv/+K6S9J8l/VwTw"
    "n6/o5nmmF3LIf/5Bwv7tM808rxAX//V7oISneVGR/vehJmJ/Kmf/RNb0lxXB/3ch+b+8/dMriuD/GNL2y+H886n0+cMKX200mX+O"
    "gVr+COJ/VkT+9BWknRLj/pfwk69DeE2R/vc5pO2bw/73ZQT5U4PA+de3FJG/5OuOR784+t+bQP8G4W1F+t+/NZHzn/Lyl78ogv87"
    "Ifsv8f03kecRnuJdRfD/V8j+QZj/0Qg/b/HUKuAnXkcaEzj/94Ei+A0B/EmuP2ndPCsis/40Bug/iDxhX3jnPxThf4pjXn8IP/8J"
    "hI8V6X+Fem75n3a6LP/jvxaMwPWP8BTfKcL/DNHN8/px9b9/AiU8xb8U6X8d9Hj9PxB+msypXyiCv0SP9fwHzZ/wFF8pgr+zwPwT"
    "5fzPN4rg7yrU/uLyLw31798qgr+7UPuL6x+JPJXs6f+jCP4eusj+T97/yfeK4O8l1P/LpfETtCrgJ74yDo1P/6R9DZTw9ClF8PfV"
    "RfTvcuff8uCdGUXwlwr0/yT57wFkvZDiv6uD+G87/3a6Gvu/iUL7P3H9727wvt4QihTpf0N1kfMH4vxHJ3hfRwjFiuAfLoRfnP/u"
    "Bu/rCaGDIvhHxLv/0trD+4hMoUQR/KOE2l98/10A7+sCobMi+Mv0WP3/2vNvV0XwVwjhl5c/d1cEf5UuYv8mb//VQxH8NbrI+UP5"
    "/VcvRfDX6uH2N0nyn2N1efuvoPMH5Cwb2VPsrqsh/50MpVosiX+0wPmTUkX47xkx61/6wfvInqa/IuNvqgD/leT4my6tfyn39cZi"
    "2Z9sgHcOzuH4q9bF7S8P1sP938vYv+8B76uEMESR/jdLj9X/njYI3rcXhKGK4J+jx2p/ao+/4Yrgnwel2idG+QfJdzS8c4Qi+BcI"
    "7X/l/a+NUgT/3kLjX1z/MgzeNxJCmSL49xHCXyOtf6xQBP+SePWvWjm8b08IVYrg31dI/yZvf1+jCP7lem7t7/eX3v9VCt1/M1aR"
    "/d+amPc/Y+B9RKcxTpH+d6iQ/k/e/nmCIvjrhOSP4vzneHgfkSlMUgR/vR7/+XOyp56iCP7GHO//VzPyX9H5t0bg/Ml0RebftVCq"
    "ZZLyt1UC688sReRvm6BUW2Ncf2bC+8ieerYi4299ju0vNkaQvwWdPxwI73sBwnxFxh85L7k5xv5H5BmLISxQpP9t1kXOP8nzP3sr"
    "gr9ZSP8mt/4vJTItRfBv1cP9n8nwfwvhfYtIn1IE//Ycnz85KgL/UxYw/xJ91iiIL8/h/HuohP7jB3q8/j+XEX6WyBQU6X/HCc2/"
    "4vYfB5L9HIQDFMG/Q0j+J3//0EGK4N+px3v+mORL9vSHKIL/JKH2l5d/rlAE/ykC/EeS689p0udvK0PvPyd7+gZF9p/nxrz/JPKk"
    "VUSmpEj/O0tA/5Bk/ztHev9ZKeT/do0i+89LoFTHxNj/DiPyBGJTokj/O18XuX9Pbv9JZCrrFMF/YY7lrxfr8v7PVwqMv02KjL8f"
    "6SL+78THH5GnEZnKEYr0v8v0+O9fJjKVJkXwXyFgf5Tk+LsqwvgTkf9vU4T/uj5m+SuRZx0JYbsi/e+aHPe/63R5/28i8//Risz/"
    "N0KpNkjiD7I//iVQItM7TpHxd5ser//FY4k9CYTjFRl/NwvYPyQ5/m6NoH8L8j/0X1zPT1Rk/N0jJP8V739EnnYqhJMU6X8/Tuj8"
    "4ymK4P+pkP2juPz3ZHjf6RBOUwT/z3Isf/m5Lu9/OMz/GXnOUmT++TXpKwnov3+oSP/7Zbz2x1SfR2R6ZyuC//6Yz9+cCe87D8K5"
    "iuB/UEj/L2f/cAG883xF8P8qx/ZXj0jr/0cLzb8XKTL/PgGlWiGFvzYQP5GnEpnKpYrg/x2U6qwY51+iT7gcwmWKjL/fJCB/vBLe"
    "eYUi+H+bY/3vM9LyxzFC88/Visg/XtTN+7rjGn9En3AthGsU6X/PC/gfSrL/vSAt/6gL9P92AvG9B3V+kyLz/5+hVDfGPP/dQt6p"
    "SP/7g9D5Z/HxR/QJN0C4WRH8f8zx+HtVev5fKTT/357D8fdTCfvTv8F3L4px/BF5OpHp3aFI/3tDj/X+D5o/kWn9RBH8bwnZn8jb"
    "H96pCP53cqz/+Ku0/LE+cP4h+pT7IPxCkfX/YyjVBTGv/0Smd48i/e8DoflHfP0n8uy7IdyrCP6Pcjz+/iG9/jcIrf8PKLL/+5zI"
    "SmLsf0Se/BCEBxXpf//Mcf/7l/T+rzGw/91Fzl5CnT+iSP/7d8z2Fw/D+4hO61FF+t9XOe5/30j3v1VC898TivQ/+Il2Zoz973FA"
    "SWS6TyrS//6T4/73fQT7n4Dzn9rpUN9Pwzt/qwj/m4LyrZPEXy7g/+M5RfAXCY0/Of7/94D0WUXGH5HVxnj/ONVnEJ3a84rgzzdy"
    "O/8UGvL25wH3b+rtgG6Bmn5JkfWvJOb1j+iTiEz7ZUX6X/sc97+Ohrz9ebmA/fmfFJn/exjx6h+JPoHolF5VpP91MWL1/0zzB65W"
    "e00R/N2McPlzkuNvtwjzf0XA/E/Ok/SA+JuKjL/ehnP/rSj+SgH+821F8O8egf+uCph/iT7lfoj/RRH8/Qzn/JkY/jKh++feVwT/"
    "MEPE/6v8+YP3FJl/+xsi9mfi6++7gPJDCB8ogn+gIXL/hLj+l+jT/w7hI0XwD84x/7uHIav/LPe9DYTlfz9RZP4pM+L1P030qUSn"
    "8aki/W9PKN/qmPlfolP5TBH8I41w/8tJjr+9JPnfoLJURMi/AvL/Scb821LtSIreL/eqkJEwHFo8BZTsqb/E9k/v6vffQPkma+L4"
    "q4PPv2qkPolM62vE3z4H+L+RsD+bZzjnzxZAjuvBvo7kb9UFwU087oqMgeER+t9cyH+YRP1XhfS/RsPE/i3Wf94u3v8WQvkul8If"
    "bH/8A3hfJwj/QfyZXf3+GSjfD6XGX3D7f0HuPiR9IIfjTzPEx98y+O5JORx/SyH/OVL1L7b/JOs+qf+iXbz/7Q/lmyeBvyak/1l5"
    "pxF//i6O/0Ao37ES+CtC7F8OgPcRm4o8xF+4i+M/GMr3Iwn8o8P4H3hfOwgFivT/FVC+C6XGf+D6Q/U5syAUKdL+9VC+syXw1wqO"
    "/2LEP3AXx7/KcM4fiLV/VWD7d4f3bYTQQZH2X2M4/n/F5r/A9teIPIXY1JUYaux/1kL5pkrxn8H2t0SfWAWhs5E7/quLBP9F+urP"
    "csh/rTec82di/S/w/L22N7yvF4RuWP8Fu/r9H4z8RWz+Cff/cjy8czdDjf1fM5TvLqnxF37+7S54Z09Djf3fNijfyVL9vzYU/+Xw"
    "zt45nH/6SMw/x8B338jh/HOU4dw/KFL/Y0LWP7LfITqNvoqs/zsk+d+qEP93R5L+DKFUEf7/REn8NcHzr93/BijS/qdI4q8T5P8H"
    "If52uzj+0xn9swj+lSH4yX6nFsIQxF+8i+Mn8tJREvjLBdt/qCL8/5mS/H9l8Pqrkf0E0akOz+H6u6fE+nu24fhfz8X6e5ak/qM8"
    "5PzxTfA+ItMdqQj/ey6U7xYp/r86lP/7BbxzL0X43wugfOdLjb/g818T4X3EpqxckfX3Ymn+qzIQP7En+w6QVirCf10G5btSCn9w"
    "+19IcEOoVqT9r4TyXSqBv15w/R2N+Pvv4vivJvySBP6GkP1XDVnPIYxRpP2vYezPxOa/YP3D/aQ/QRinyPx/naT+u1LQ/+YERea/"
    "G6XXv0D+RxsL7zua2FQp0v9vgfL9QAJ/Y8j4t/KegvgH7OL4byf6Agn8q0Lm/8nwPuLTZ5oi+687oHwTpeSfwfo3Is+pgzAjh/uv"
    "mRL7r5/Ad4/L4f7rx2StlNp/BPNfRJ/4FNT0bEX2X3ca5nkZ8f4XPP+eT87TQZiryPrzc8n1tyJE/0T42QchzFdk/fmF5PpTHmz/"
    "pT8GKBfDOxcqMv/eJ2n/WyEgfzgI3rkoh/PvPhLzL+mrl+Rw/r1f0v6wPET/YuW9RJHx97C0/Umw/SXhJ4hN976K7H8ehfIdLyX/"
    "CB5/RJ5EeIrliqw/j0H5bpDiP8T83+6vSP9/Unr9CdY/kvs0psM7D1Rk/fmt9PpTI6R/PTiH688hEuvPM8z551ysP09L6l8qBP1P"
    "rlCE/39W0v6oIkT+1pWs5xBWKjL//l7S/r08RP9g5d2gyPzzouT8Uykof1qliP3hS4bj/16s/4v5XzxMkfH/B8nxXx2y/9+PjCdy"
    "pl8R/vNPkvb/lSHjn9gT/JD4NFFk/ntNUv9YHsx/2uN/gyL855uS+ofqEPvrUfC+E4hPH0XwvyNpf14eIn8m52maCE+nyPz3V0n9"
    "c7mA/Ic8zYrMf+9Jz3/B+K9D3n+rIvPfh9Lz3yqh+W+7IuP/H5L77yrB879HKdL/P5Xu/8HnX2/A/n+MIv3/X1C+i6XWv2D81yD+"
    "4xTp/19Ktn91MP9n9/8diqx/30D5bpPCH3z/4iPY/jsVGf/fQflOlJr/g+VvR8D7RhCfDoqM/++l/Y+Inf84RZH2N1Jy81+5oP3V"
    "aYq0fyYlt/+pCdG//QrwEpvLMxRp/wLAf7pU/w9uf+LPhdi0n6lI+7dLye1/KkPmvy2AdzyEsxRp/w4pWfvLYP53NfEnAuEcRdq/"
    "k2T7V4Ws/3fi+n+eIvi7Av5rpOS/YvrXCxTp/7sB/lOl2r9RaP2/SBH8vSTHf1Ww/MvGf4ki+HdPyfk/qhSU/16mCP7SlJz9SUXw"
    "/Gfjv0IR/AMA/zYp/OVC+K9SBP8gyfavDLH/vBvXv6sVwT8kJSv/aRBq/2sVwT8sJbf/rxSc/69XBP8IyfavFGz/GxXBvxfgP1dq"
    "/x98/v1Ucp4Zws2K4K9IyZ2/LQ+x/7kN8BKfVrcqgr9akv8tF1z/b1cEf60k/1seIv//JeAlPp1+rAj+cSlZ+2Mx+8ufKoJ/gqT8"
    "rypk/rPy/pki+CenZOXf9UL4f66I/99pgH+JLrP+i/H/9yD+0l3d/3/KuX9djP8VG//3Iv4Ouzj++YD/QKn5X4z/u08R/AtTsv4H"
    "xNb/BxTp/4sAf2ddZv8vpv9+SBH8+wL+Ml1G/yVm//KwIvP/AYC/nS4z/4mt/48qgv9QwP8r4fEffAqlDPKfCfRziftXVpL5p9D8"
    "22x4bx19+2bIrUKTfToz+odfpPD+LV3ba5fmv/M07Xr823TIs96u8TooxZH0zqOVULNVmtz9f98aNv4Bu7T9WRr8D+L4mwOom2nu"
    "m6Ac6wA73wMr6PzjdyNXBYP/KQd//10Z/xkpx/+eDP4yb/z0PA+x6X5aEfxnAv6d0vi956HaCOffzk6x949tpCWoo29v9M2/1uce"
    "FFL/x8L7yJmKZ536L92V6/8cKO99EfCP8Rl/p8H7yJnO5xXBfz6U96EI+Ot92v/PgPsDCC8ogv+iiO2/KmT+fUkR/JdGbH+vc9hV"
    "gPgjwP02hD8ogv+KiO3vdQ6E4H8OcBOb6j8qgv9HEdt/tM/4J/m+C9hfVQT/tYD/gQj46wLwkzM1rymC/wbA/3AE/A0h898biuC/"
    "OWL7e/lBgvGv3QTvexmwv6UI/tsitr/XOfgq7P/kTNE7iuD/ceT2r/HFT56/KoL/zojtXxsy/v+mCP6fp5z7n2TwrwzB/74i+Imc"
    "6J4I+Bt91r/XATfxKfGhIvjvi9j+Xn7I2PH/d0XwPxix/b3OgVcx/f9jRfA/HLn9R3u2/18A9z8hfKoI/l9Hbv9a3/7fHt75mSL4"
    "n0g591/K4a/zxP8Juf8WwueK4H8K8J8XCX+9J/6O8D5ypuRLRfA/A2W9NRL+Rk/8XwBucqb2a0XwPwf4b4yAv8J7/6N3gfd1g/Bv"
    "RfC/AGW9NhJ+b/nXK+TuDXjnd4rgf5mxf5HD77n+0/NEPSH8VxH8f4w4/1f47P/+Q3DDO7WUGvj/HLn9vdf/3vA+cqbIUAT/G5Hb"
    "33v9J+fp8+GdaUXwvw3lvCoSfu/1vx+8rz+EPEXw/zVy//de/8l5+kIIBYrgfw/KeUUE/JU+6/9AeN9gCEWK4P8w5fg/l8Pvvf6n"
    "4H0jIRQrgv8fEfF7nYNg9/8dFMH/KZTzgkj4VwbiL1EE/7+gnOdEwt8QiL+zIvi/hHLeHAn/qkD8XRXB/03Ksb+TW//KA/F3VwT/"
    "d1DOqyPhrwzE30MR/N9HnP8rvO0fbPy9FMFvpKPN/xXe8l8bfx9F8GfSUds/eP3vqwj+gsjtH7z+lyqCv106Gv9fEbL+D1AEf4fI"
    "/T94/R+kCP5O6Wj738qQ9X+IIvi7pqPJfyoD7F/IM1QR/LtFxu8t/90DcO8JYbgi+Hulo+7/qwPbf4Qi+HcH/LdHwu8t/yb+VMoh"
    "jFIEf2k6mv6r0kf/b+Vdpgj+gelo+79KH/k/8adSCaFCEfxDIuMfE9j+VYrgH5aOpv+s9NZ/aMSf6AwINYrgH5GOtv+v9Ob/7fxr"
    "FcG/V2T83vqf0YCb+FQZqwj+isjzf0Ng+49XBH915PnPW/81BnBPgTBREfy1kfGvCmz/yYrgHxdx/q/y0f9NAtzEp8xURfBPjDj/"
    "VYXY/05XBP+UyPi99Z/EnxTxqTFTEfzTI8q/qkL2/7MVwT8rovynymf/Pwtwz4MwVxH8cwH/aZHwB+//5yuCfwHgPyUSfu/9P/Gn"
    "tQ+EhYrgXwT4j4uEP3j/v0gR/IsB/zGR8Hvv//cm/uQgLFYE/1LAvyMS/uD9/1JF8C+LyP9W+ez/FwDugyEsUwT//mmSbxT8wfv/"
    "/RTBfyDg3xAJv/f+fznxJwjhAEXwHxy5/YP3/wcpgv/QyO3vvf/fH3DXQThEEfx16Wjnn6p99j9HpkzfbysUwd8A+LdGwu/J/2mN"
    "gHsjhJWK4F8VGb/3+rcecK+B0KAI/sMAf3Mk/N77322Aey2EVYrgPzwy/mD7r8MUwb8uMv5g/udwRfBvAPybI+Gv8sV/BGBfpwj+"
    "TZHb33v/txpwN0HYoAj+zZHxe/O/9eQ+CQibFMHfHLn/B9v/blYE/9bI+IPtX5sVwb89svwrWP+1VRH8R6WJ3+co7e/t/2sL4CY+"
    "pbcrgv8YwD8/Ev5g+8+jFMF/XMT2r/Tx/3QC4P4dnAE+RhH8OwD/okjj39//4fGA/ThF8O+MiL86xP/XDkXwnxQRv4//cf1kcp8e"
    "8WmtCP5TAP/cSPb//v2fPCcpgv+0iPjLQvCfogj+MyLN//7+139A/GmlxO9/OBPyf7LAyZ+8s973Bgoz/9EB9X8J5H00udPeqf9+"
    "rV3/Z0jgvxPw361Z9z/U0dr3R0+8DlT43sJRE8H//U8h/2GabP37tj/1JyzlfxLy30MYP8m92sf7Prl/RNfPg/zPInf6Oe3fe1ce"
    "f3cD/gZp/GP88GuXkfP8EM5WBP8vGPsTcfxlvu3/JPCexKf9uYrgvw/wr5DGX+WLn949Te40VAT/A4B/P2n8dYH4yXOhIvgfAvyH"
    "SeOv8MV/Bc6/FyuC/+FI7V/pO/+R+0zInTKXKoL/Ucb+TBz/6MD+fzW501MR/I+nnft/xPGX+7a/lfeViuD/DSN/FMdfHYr/R4rg"
    "/y2jfxbHXxuK/xpF8D8Tgf+Lk/9/FvLfDe9fW0TvnKvT1sObmwP2f1UB8q/bcP253qn/3Xfl+n8R8FtIZPD7yD+0WwD3dcSnrCL4"
    "Xwb8+0fA77f/JvdJkDtVblYE/yuA/8II+MtD5D+3KoL/VcC/JgL+yhD57+2K4H8t0viP7/7BNyD/U/FveyP2OszTL//KgPmH3Ofx"
    "Uwg/ceq/zy7tfxXwPxgBf2XI+LtTEfx/BfwvRsAfdv/pXYrgfz9i//dbf34D8p+fAfa7FcH/EeD/gTR+f/nrM4D/Dgn588eQ/0ZO"
    "/t9I/7VuHq4Uxt8LavxxyH/vjKb93qn/Hrty/VfB/ct98W8LIPeVtJ6Jd9cy+PfogNvOvfHfC7gfJ3dKOfhH79L+vzKO/58ZkF8T"
    "bf16vAW8CWKboSSb7F44kp78InXjLX94DPvegw7+Ea2IX3r9/Rr6f1Ha/Nt8yL2ejr6NeAP5KqleAPdv6w+Q+9TJnZIO/opduf2/"
    "AOwLtWD8wbe+O8+QCPX/FeRfgn9bAnc+b4TczbvmqwJmeu+nD9Q4uc/qfgiPOPU/rrXr/1GJ+bcdjL/FNv5GbTXlPs35l5wxlJx/"
    "7fr/tYO/067c/woB/9qA9hfte+QZEKH/tc84/c9r/i+XnP+tvJ9RZP4fEvP8/zz2/acUmf+7An7iqyiu+f838K6nyR3oisz/nTK5"
    "nf+7ZOKd/8l9Zk8SG8Qczv/PSsz/AxOa/59TZP7vn+P5f3DI/F8hOf//kvj/hHe+6NR/9S7t/zvPOf8fx/gj94n1A/wv5XD8vSwx"
    "/s6Fsh6UwPh7xcHfcVdu/7MzBLez/18P+W+k1n8bsCeQm77FVsEhgPgPgHsA8PR/dPAX7tL+HwH/SEH85QL4rbz/7OAv2pXxL8k4"
    "/o95+fdmin+l8DwwCBC/Crj7Qvt/4OCfuEv7/8mw+q+NdLVpBk5oDeRtzgGN1OZSFP9rgPtNCG84+HvuyviHA/5yIfzlQvitvN9S"
    "BP+ewvgrhPC/DrjfhfCOIvhHCOOvlGr/vyqCf6Qw/ioh/H8B3OROub8pgn+UMP5qqfZ/XxH8ewnjrxHCT+6TJHdKfagI/jJh/KOl"
    "2v/viuAvF8ZfK4T/I8D9CYSPFcFfIYx/jFT7f6oI/kph/HVC+Ml9kl9A+EwR/FXC+FdKtf/niuCvFsZfL4Sf3Cf5FYQvFcFfI4y/"
    "Qar9v1YE/2hh/I0i+LV/kvuPYf/7b0Xw1wrjXyXV/t8pgn+MxP5XRP71LZE9QvivIvjHSuCXkX9paTXwj5PAXxGOX/sPtDu5U9JQ"
    "BP94CfyVEu2fVgT/BAn8VQL4U4A7H0KeIvgnSuCvlmj/AkXwT5LAXyOAXwfcndCmTAX8kyXwj5Zo/2JF8E+RwF8rgJ/cJ9sRQgdF"
    "8E+VwD9Gov1LFME/TQJ/ncD63x5wd4PQWRH80yXwr5Ro/66K4J8hgb9eAH8XwN0TQndF8M+UwN8g0f49FME/SwJ/o8D4J/cJ94bQ"
    "SxH8syXwrxJsf3Knbh9F8M8RxC9ihzY8gv3ZXMj/TAH7C8H89X5Q7/3T4vZP5KyO5X9pDuSwSdsCebstoaxShFlBDGfsn0rTcdkf"
    "ep2Er/TkRyPdf8TYH4bjD26Fsgjtv5ixPwyzPxKRP/wJ5A/kTtNB6bjsj8THYaT7NyTtj44NkT+S+5z3hDAkHZf9UbL495e0PwrD"
    "PxhwDyU+1WKbf5PFv0zS/ihoDrTkz8OJT7vY8PvPP7UxzD/Lc7z+7Af5d5Vef8wT6Lw8kKw/5D7pURLrz4EJrT8jY1t/TDoSdr9h"
    "NnBR2v+gHK8/h0isP6LyX+JTvVyR9ecHMa8/ZeQ+BQiTFFl/To55/SH3iZM7tasUWX9WSq4/xwrqP2sUwV8vaf8ahr8ScJM7tWsV"
    "wd8gaf8q2v5jFcHfKGn/GsZ/jQHcEyCMT5z/qsjSx0W6/ywh+9eJMbe/yX+Uxc5/rI7Z/nU04N4bwuRE8MfPfx2WkP3r1ATwh+0B"
    "ouBfI2n/yo4/fkQQ/FMA9wwI0xWZ/w6XtH8Vnf9nKoJ/raT9axj+aYB7HoTZiuBfJ2n/Ktr+cxXBv17S/jUM/xzAvYDcqaQI/g2S"
    "9q+i7b9QEfwbJe1fQ/BrswA3uVN5kSL4N0nav4q2/2JF8B8Rs/3rPoB7X3KnjCL4Nydk/7pMEfxNMdu/LgHcBxKf/orgb07I/vUA"
    "RfBvidn+dX/AfTCEgxTBvzUh+9dDFMG/LWb71+WAezW500YR/NsTsn9dqQj+I2O2f60D3I3kTgNF8B8lbf96rFD7r1IE/9HS9q+B"
    "+LV6wL2W3GmkCP5jpO1fxdr/cEXwHytt/xqMfw3xJw1hnSL4j5O2f/WXv7Ltv6EV9B9x2J8cH7P963rAfQSETYrI/3ckYP/aBNg3"
    "K6L/OSHH9kc7I9m/bve1f90C9b5Nwv7o1Ej2R5We52FY+6OtMdsfJXb/cY7tj84Qtj8K74EjIuR/Vob4rdQC/F+ac46I/q0P0/5H"
    "pePyf+k//4/xmf+Pluj/3wr5v2yS9n95bDou/5f+9pc1Max/38Ts//IYwE3v9EvH5f8y2fn//IT8X54Qs/1fUuv/gzH7v9wBuB+D"
    "cHbM9n8m/orY8f8iZv+XOwH3yRBOSoT/qYwd/wUJ+b88JRH8VbHjvzBm/5cnkvuMyJ3eieCvjh3/RQn5vzwjEfw1seO/OGb/l6cD"
    "7h9CODMR/KNjx39JQvZ/ZyWCvzZ2/JfGbP93KuD+EYRzFLF/u0zS/o/lvys87N+svM9TRP51uaT9X5j9w7nkPlUIFyiC/4qE7P8u"
    "UgT/lTHb/50PuC+HcIki+K+StP8TOX9InstaQf5bH8P+90cx+7+8FHBfCeEKReSfVyfk//IqRda/ayTt/9j+15C9/mkXA+6fQLha"
    "kfF/bUL2f9cqgv+6mO3/rgHcN0C4XhH81ydk/3ejIvhviNn+7zrAfRuEmxXBf2NC9n+3KoL/Jmn7v2D99y2A+w4It7cC/9MYA/9z"
    "c0L2fz9WhP+5JWb7v5sA9y8g/FQR/udWafs/q/9ly8PY9v+ZIuP/tpjt/+4E3HdD+Lki+G9PyP/lPYrgvyNm/5d3Ae77IdyrCP4f"
    "J+T/8j5F8P8kZv+XvwTcv4LwgCL4f5qQ/8uHFMF/Z8z2fw8C7kcgPKwI/p8lYP/3a8D+qCL478qx/d/PY/Z/+TjU+5MS9k+/TMj/"
    "2BOK2P/dl2P7vwek/V9a/He1F/+tHQ/1/jKE3yrif+ypmP2PPQW4fw/hGUX8j/06Zv9jTwPuZyH8TpH59+EE/I89D9ifUwT/Izle"
    "fx6N5P/Sf/15Aer9JYn15/GE1p8XFVl/nsjx+vObBPxf9oV3vpKI/Wv89o9fxGz/+gfi+x7e+W4i9q/x2399ErP96x8B958hvKqI"
    "/eMzCdm/vqaI/Pd3kvavrP6hxsP+60+A+20Ibyiy/j4raf/K4h8dYP/2liL4n5O0fw3jv94E3H+B8I4i+J+XtH8VtX/6ayv4X6+L"
    "Qf/3+5jtX18H3F9A+Jsi8/8LCfm/fF+R878vxnz/+3uA+yMIHyaCP/7zPy8ldP/73xWxf3855vvfPwDc/4TwsSLnf/6Q0P3vnypy"
    "/uuVmO1fPwHc/4LwmSLnf/6YkP3r54qc//lTzPe//wNwZ+CdXypi//NqQve/f63I/u/P0vavFv9ZmTUbEfnPV4D7Wwj/VoT/fy0h"
    "+9fvFMH/esz2r98Q3PDO/yqC/42E7F+1jBr434zZ/+X30O4peKehCP63pO1fxfxfpTNJ7/8rY/H/8XbM9q//gfZvD+/MyyRv/7wq"
    "BvzvJOT/siCjBv/zl5jtX/Phfe0gFGXU4H/+Km3/6sjf6j34HyvvYkXmv3djtn8thPd1gtBBEfx/S8j+tUQR/O/FbP/aEd7XDUJn"
    "RfC/n5D9a1dF8H8gbf8ayP9oXeB9u0Ho3gr8T1kM6/+HCdi/9oR39sioIf//KMf2R3+P2f61N7xv94y4/dE/E7I/6pNJ4v7d+PUf"
    "n+XY/ujzHPu//DrU/2W43y/N8X+pHwn7n4HwztJMXP4v5fn//hL9/3v47tYE/F8OcPB33ZX5//9AOecGtL87T/f6w++HBkTof3oe"
    "rBX4twXw/pXY58e4bO6E69/GP8Sp/5pW7H/S+AvzHG/G3uOvTGr8DQbcw8mcnsD4E+1/QyXGXx7gXxw6/rz5H14jzY6/YRk17F/T"
    "ec76Ez7+gvtClPFXkOesP17jr0py/A2Ceh9DfMomMv7KYx9/JTGPvxGEn4QwKofjby+J8dc+8vjLlgew469MkfHXLsfjr2PI+KuO"
    "uP5VKTL+dot5/FUC7loI1TkcfzUS469rC8bfqoDxN1qR8dc5x+Ove8j4q5Ebf1oF1PssCOMSGH8C/U8af1/B8eelf+LnfzL+xgLu"
    "SRDGxzz+ZPrfBInx1zvy+KvI0gew42+iIuOvZ47H3+4h42+05Piz8p6qyPgbHHn8Za/FZPxNAdwzIUzL4fibLjH+BgiNP7H9N9v+"
    "MxQZf6VS46889vE3KGT81Uryn5Oh3hdCmJMI/1kRO/85Imb+czbgXkBkajnkP+dJjL9hLVj/jg0Yf/MVGX975Hj87Rk4/kS0Ps5T"
    "GiH/UZD/Nt3SfzRg26+hWseR2OKONqyS6kFqfEZFBbT4E4am7QNtv8hp/7Jduf2rAX9nafze7VIbof7HMu2/Gd63iqInpaiHfxsg"
    "J+9aiUv/MxHyH8f8/Tyd6CGzcxQ5f0GesPy1HRNffuPOK3WLur/3/ffn65oE4rjzh3sLAvCLjMaW5n+hTvSA62Bv0QT/Tac9wlv/"
    "722N19L6vyjH9X+xMP7aBPDDvQU5xf/995cGjr+yxMffZTlu/8sD8Zcnjv+KHOO/Msfzz1XC429M7OOPLMP/hc8ppCTA8qTl4+dC"
    "pO2QtkfaEWknpF0006cPiXdH2gNpL6R9kPZFWop0ANJBSIdopn0MiQ9DuidTvlEYL0NagbQKaQ3SWqRjNXO9JfEJSCchnYJ0GtIZ"
    "SGcBnY3xuUjnI12IdBHSxUiXIl2GdD+mzAdi/GCkhyKtQ1qPtBHpaqRrkK5Fuh7pRsq7mfHNSJuRbkW6HelRSI9BehzSHUh3Aj0R"
    "4ycDPQXjpyE9g8HxQ4ifhZ/PQXoe0guQXoT0EqSXIb0C6VVIr0Z6LdLrkd6I9GaktyK9HemPkf4U6c+Q/hzpPUjvBfpLCPdBuB/C"
    "AxAehPAQ/v1hoI9g/NdIH2ew/gbiT+Hnp5n0ZyH+HH7+PdIXkb6M9BWkf0L6Z6SvI30T6dtI/4L0XaB/g/Aefv4A6UdI/4H0E6T/"
    "RPovpF8w5fwa4t/g52+R/gfp90jJDoGOf6QZoHkYL0BapDvvbI/xjkg7Ie2CtBvS3ZD2RNob6e5I+yHtj3Qg0EEQBuPnPZAOQ7on"
    "0pFI90JajrQSaTXS0UjHIB0HdDyECfh5EtIpSKcxGGdifDbSuUjnI12IdBHSxUiXIl2GdD+kBwA9EMJB+PkQpCuQrkTagHQV0sOQ"
    "Ho50HdINTFmPwHgT0i1ItyE9EunRSI9FejzSE5CeiPRkpKciPR3oGRg/E+gPMX42U4bzMH4B0ouYv12K8cuRXsn87WqMX8uk3YDx"
    "m5DewvztdojfgZ9/gvROpHchvRvpL4Dei/H7kD6A9CGkDyN9FOljQB/H+JNIn0L6NFOOZyH+HH7+PZP+EsRfxs+vIP0T8/fXIP46"
    "fn4T6dtI/4L0XaTvAX0f4x8i/Tvzrk8g/il+/oxJ/wLiX+Lnr5n0byH+nfWZSddBdmAY5uc00jykBYbzvXYQL8bPHZj0ThDvjJ+7"
    "Iu3O/L0nxHvh5z5I+yItRToA6SCkQ5AORToc6Qiko5j3l2O8EmgVhGoINRBGQ6iFMAbCWAjjIIyHMAHCRAiTIEyGMAXCVAjTIEyH"
    "MAPCTAizIMxm8qHjHz4vwLS9gS7C+GKgSzC+L9LlQPfD+AFID0J6CNBDMV4HdCXGG4A2Ynw10MMwfjjSdUg3IN0E9AiMNyHdAnQr"
    "xrcDPRLjRyM9FuhxEI7HzycA3Ynxk4CejPFTgZ6G8TOYevghEz8H4+cBPR/jFwK9COOXAL0U45cDvQLjVwH9EfOeazF+PdAbMH4T"
    "0JsxfivQ27i2oOs/pv0M6F0YvxvoPRi/F+gvmd89gPGHgP4K448g/TXSx4E+gfHfAH2Ky/d3+Pk5oM9j/AXmOy9j/BWgf8T4q0D/"
    "jPHXgb6B8beAvo3xvyB9F+jfMP4+0A8w/hHQv2P8Y6CfYPyfQD/D+OdAv8D4V0C/xvi/gX6L8f8QinENmH49hes/0DTG84DmY7wQ"
    "aBHGi4G2x3hHoCUY7wy0C8a7Ae2O8R5Ae2K8N9A+GO8LtB/G+yMdiHQw0j2ADsX4cKB7Ynwk0FEYLwNajvFKoFUYrwE6GuNjgI7F"
    "+HikE4FOwvgUoFMxPh3oDAgzIcyCMBvT5wKdh/EFSPdGug/QxRCWQFiKacuALoewH4T9Me1AoAdBOBjCIZi2AmgdxuuBNkBohLAK"
    "wmoIh0FYA+FwCGshrIOwHsIGCBshbIJwBITNEJogNEPYAmErhG0QtkM4EsJREI6GcAyEYyEcB+F4CDsgnABhJ4QTIZwE4WQIp0A4"
    "Fct1OtIfIP0h0LNSTn8/F+Ln4ecLgF6I8YuBXoLxy4BejvErgV6F8auBXoPx64Bej/Ebgd6E8VuA3orx24HegfGfAP0pxn8G9C6M"
    "3w30HozfC/SXGL8f6AMYfwjorzD+CNBHMf4Y0Mcx/iTQ32D8t0CfxvjvgD6L8eeB/h7jLwJ9CeN/APoKxv8E9FWMvwb0dYy/CfQt"
    "jL8D9C8Yfxfo3zD+PtAPMP4R0L9j/GOgn2D8n0A/w/jnQL/A+FdAv8b4v4F+i/H/EIpxjfhLSOP4B5rGeB7QfIwXAi3CeDE5Z43x"
    "jkBLMN4ZaBeMdwPaHeM9gPbEeG+gfTDeF2g/jPcHOgDjg4AOxvgeQIdifDjQPTE+EugojJcBLcd4JdAqjNcAHY3xMUDHYnw80AkY"
    "nwR0MsanAp2G8RlAZ2J8NtA5GJ8HdD7GFwLdG+P7IF2CdF+ky4Huh/EDkB6E9BCkK5CuBFqP8Uakq5GuQboW6XqkG5EegbQJ6Rak"
    "25AeifRopMciPR7pCUhPRHoy0lORno70B0jJPePknu2z8b5pcvcwuXf5fLx/mNxDTO7hvRjvoyV3k16G99NegfeUXoX3VZP7Ksnd"
    "heTexuvw/kJyjyG5x+8mvM+O3G12K95vdzvec/ZjvO/SmoPIvU93MZ/vwTi5D+eXGL8f6YNIf4X0EaTk/ojHMP4E3mdA+X+kTyP9"
    "HVLi6/t59Pv+Aqa9hPQPSIlf2j9h/M9IX0dKfFa+hfF30H8lHf/ox/A9/PwB+rX7L/p3+wfGP0H6T/R7RfxffY5pXzJ18Q36xSH+"
    "cYh/GOIrgfhJIT4zqL8Q9JtB/GcQ/xEZ9KNAztQTfwJ0/4+0OOO8l5y5LcHPnZn0bngOczc8j0jOJRLfxOSMXB88J0d8NffD80r/"
    "xXM7dPwz7yFnKYZmsnm+XAWi35+P5VnIlGsfJr4U4vt6lPkAJu1gJr4C4nW7CMYToRwnYVlOYcp0OhM/E+I/ZD6fg/HzdqF2uhvK"
    "cg+W516mXPcz8Ycg/iuPMj/GpD3JxH8L8ad3EYz/gHJ8jGX5lCnTv5j4lxD/ivn8b4x/Z6Uh1fKc76QwnkGaz/ytCOPFSDswf+uE"
    "8S5IuzF/64HxXkj7MH/rh/H+SAcyfxuC8aFIhzN/G4nxvYCWQSiHUAGhkvlODcRHQ6iFMIZJHw/xCcznyRhve9qetqftaXvanv+1"
    "pxj1gETfj1sCsGjTNKL3J3YARO9fBKEAAtH9d4bQAQLR/xMbOqL/J7r/3VH/343aBAL/r5lnzHuhjUFvzfR50BMC0f/3o7aTmtaf"
    "2nCC/wKN+DKF/T/1aWLq/4dCGEZ9XMD+n9rawRlXCET/vxc9GWH6ESH6f2IxS/T/1RCI/n80tQ2E9R+Cpf8fD4Ho/ydCIPr/yRCI"
    "/n8q9QMB8n+si5mWrrSte7Q9bU/b0/a0PW1P29P2tD1tT9vT9rQ9/0+e/wPuAM5H"
)


# ============================================================ fő program
import sys, os, zlib, base64, urllib.parse

def _template_bytes():
    return zlib.decompress(base64.b64decode(TEMPLATE_B64))

def path_to_url(p):
    p = os.path.abspath(p).replace('\\', '/')
    if len(p) > 1 and p[1] == ':':
        head, rest = p[:2], p[2:]
    else:
        head, rest = '', p
    return 'file:///' + head + urllib.parse.quote(rest, safe='/') if head else 'file://' + urllib.parse.quote(rest, safe='/')

def find_wav(name, arr_dir, stored_folder, extra_dir=None):
    cands = []
    if extra_dir: cands += [os.path.join(extra_dir, name)]
    last = stored_folder.replace('\\', '/').rstrip('/').split('/')[-1] if stored_folder else ''
    cands += [os.path.join(arr_dir, name)]
    if last: cands += [os.path.join(arr_dir, last, name), os.path.join(os.path.dirname(arr_dir), last, name)]
    if stored_folder: cands += [stored_folder.replace('/', os.sep) + os.sep + name]
    for c in cands:
        if os.path.isfile(c): return os.path.abspath(c)
    base = extra_dir or arr_dir
    for r, _, fs in os.walk(base):
        for f in fs:
            if f.lower() == name.lower(): return os.path.abspath(os.path.join(r, f))
    return None

def convert(arr_path, out_path=None, wav_dir=None, log=print, tracks=None, flat=False):
    model = parse(arr_path)
    if tracks:
        model['tracks'] = [t for t in model['tracks'] if t['track'] in tracks]
        if not model['tracks']: raise ValueError('A megadott sávok nem léteznek.')
    if flat:
        for t in model['tracks']:
            for c in t['clips']: c['gain_end'] = c['gain_start']
    if not model['sample_rate']:
        raise ValueError('Az ARR-ben nem található mintavételi frekvencia.')
    arr_dir = os.path.dirname(os.path.abspath(arr_path))
    used = []
    for t in model['tracks']:
        for c in t['clips']:
            if c['file'] is None:
                raise ValueError('A(z) "%s" klip forrásfájlja nem azonosítható.' % c['name'])
            c['file_index'] = model['files'].index(c['file'])
            if c['file_index'] not in used: used.append(c['file_index'])
    if not used:
        raise ValueError('Az ARR-ben nincs klip.')
    wav, missing, warns = {}, [], []
    resolved = {}
    if model['version'] in ('AFFV2.1', 'AFFV2.2'):
        idmap = {}
        for d in [x for x in (wav_dir, arr_dir) if x]:
            for r, _, fs in os.walk(d):
                for f in fs:
                    if f.lower().endswith(('.tak1a', '.atak1a')):
                        k = tak_id(os.path.join(r, f))
                        if k: idmap.setdefault(k, os.path.join(r, f))
        outdir = os.path.splitext(os.path.abspath(arr_path))[0] + '_wav'
        for i in used:
            key = model['files'][i][3:]
            if key not in idmap:
                missing.append(model['files'][i]); continue
            tk = idmap[key]; base = os.path.splitext(os.path.basename(tk))[0]
            os.makedirs(outdir, exist_ok=True)
            w = os.path.join(outdir, base + '.wav')
            if not os.path.isfile(w): tak_to_wav(tk, w)
            resolved[i] = w
            model['files'][i] = base + '.wav'
    for i in used:
        if i in resolved: p = resolved[i]
        elif missing and model['version'] in ('AFFV2.1', 'AFFV2.2'): continue
        else:
            full = model['files'][i]
            if '\\' in full or '/' in full:      # 2.8: teljes tárolt útvonal
                p = full if os.path.isfile(full) else find_wav(full.replace('/', '\\').split('\\')[-1], arr_dir,
                                                                os.path.dirname(full.replace('\\', '/')), wav_dir)
                model['files'][i] = full.replace('/', '\\').split('\\')[-1]
            else:
                p = find_wav(full, arr_dir, model['folder'], wav_dir)
        name = model['files'][i]
        if not p: missing.append(name); continue
        summary, nsamp, rate, ch = wav_info(p)
        if rate != model['sample_rate']:
            warns.append('%s: a WAV mintavétele (%d Hz) eltér a projektétől (%d Hz).' % (name, rate, model['sample_rate']))
        wav[i] = (summary, nsamp, path_to_url(p))
        log('  hang: %s -> %s' % (name, p))
    if missing:
        raise FileNotFoundError('Nem található hangfájl: ' + ', '.join(missing) +
                                '\nTedd a WAV-okat az ARR mellé (vagy egy abban lévő almappába), és próbáld újra.')
    root = build_aaf(model, _template_bytes(), wav)
    if not out_path and model.get('out_stem'):
        out_path = os.path.join(os.path.dirname(os.path.abspath(arr_path)), model['out_stem'] + '.aaf')
    out_path = out_path or os.path.splitext(arr_path)[0] + '.aaf'
    write_cfb(root, out_path)
    n = sum(len(t['clips']) for t in model['tracks'])
    return out_path, len(model['tracks']), n, warns

def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    wav_dir = None; tracks = None; flat = '--flat' in sys.argv
    for a in sys.argv[1:]:
        if a.startswith('--wavdir='): wav_dir = a.split('=', 1)[1]
        if a.startswith('--tracks='):
            tracks = set()
            for part in a.split('=', 1)[1].split(','):
                lo, _, hi = part.partition('-'); tracks.update(range(int(lo), int(hi or lo) + 1))
    if not args:
        try:
            import tkinter as tk
            from tkinter import filedialog, messagebox
            r = tk.Tk(); r.withdraw()
            p = filedialog.askopenfilename(title='Soundscape ARR kiválasztása', filetypes=[('Soundscape ARR / DAT fejléc', '*.arr *.ARR header_copy1.bin *.bin'), ('Minden fájl', '*.*')])
            if not p: return
            try:
                out, nt, nc, warns = convert(p, wav_dir=wav_dir, log=lambda *_: None)
                messagebox.showinfo('Kész', 'Elkészült: %s\n%d sáv, %d klip.%s' % (out, nt, nc, ('\n\nFigyelem:\n' + '\n'.join(warns)) if warns else ''))
            except Exception as e:
                messagebox.showerror('Hiba', str(e))
            return
        except ImportError:
            print('Használat: python arr2aaf.py projekt.ARR [--wavdir=MAPPA]'); return
    rc = 0
    for p in args:
        print('Feldolgozás:', p)
        try:
            out, nt, nc, warns = convert(p, out_path=(os.path.splitext(p)[0] + ('_t' + '_'.join(map(str, sorted(tracks))) if tracks else '') + ('_flat' if flat else '') + '.aaf') if (tracks or flat) else None, wav_dir=wav_dir, tracks=tracks, flat=flat)
            print('  kész: %s (%d sáv, %d klip)' % (out, nt, nc))
            for w in warns: print('  FIGYELEM:', w)
        except Exception as e:
            print('  HIBA:', e); rc = 1
    sys.exit(rc)

if __name__ == '__main__':
    main()
