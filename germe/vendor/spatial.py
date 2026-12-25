from dataclasses import dataclass, field, asdict
from collections import deque
from math import sqrt, hypot, sin, cos, sinh, cosh, acos, radians, pi, isfinite
from itertools import product

G = 9.80665
C = 299_792_458.0
PAS = 2.0
ZERO = (0., 0., 0.)
AXES = ((1,0,0),(-1,0,0),(0,1,0),(0,-1,0),(0,0,1),(0,0,-1))
IDENTITE = (1., 0., 0., 0.)
NOMS_AXES = ("+X · vers poupe", "−X · vers proue", "+Y", "−Y", "+Z", "−Z")


def add(a,b): return tuple(x+y for x,y in zip(a,b))
def sub(a,b): return tuple(x-y for x,y in zip(a,b))
def mul(a,k): return tuple(x*k for x in a)
def dot(a,b): return sum(x*y for x,y in zip(a,b))
def norme(a): return hypot(*a)
@dataclass
class Surface:
    normale: tuple
    materiau: str="acier"
    ouverture: bool=False
    etat: int=1000
    def __post_init__(self):
        self.normale=tuple(self.normale)
        if self.normale not in AXES: raise ValueError("Face invalide")
    @property
    def magnetique(self): return self.materiau=="acier" and not self.ouverture and self.etat>=300
    @property
    def ferme(self): return not self.ouverture and self.etat>=300


@dataclass
class Cellule:
    type: str="pont"
    materiau: str="acier"
    nom: str="Volume habitable"
    etat: int=1000
    compartiment: str=""
    surfaces: list = field(default_factory=list)
    objets: list = field(default_factory=list)

    @property
    def accessible(self): return self.type in ("pont","porte","sas") and self.etat>=300
    def surface(self,n): return next((s for s in self.surfaces if s.normale==tuple(n)),None)


class Plan3D:
    def __init__(self):
        self.cases={}
        self.gens={}
        self.tambour=None
        self.origine=ZERO
        self.budget=0.
        self.masse_ajoutee=0.
        self.axe=(-1,0,0)
        self.modele="garant_3d"

    def libre(self,a,b):
        if a not in self.cases or b not in self.cases: return False
        ca,cb=self.cases[a],self.cases[b]
        if not ca.accessible or not cb.accessible: return False
        d=sub(b,a)
        if d not in AXES: return False
        sa=ca.surface(mul(d,-1)); sb=cb.surface(d)
        return not any(s and s.ferme for s in (sa,sb))

    def chemin(self,a,b):
        if a not in self.cases or b not in self.cases or not self.cases[a].accessible or not self.cases[b].accessible:
            raise ValueError("Départ ou arrivée inaccessible")
        file=deque([a]); prev={a:None}
        while file:
            c=file.popleft()
            if c==b:
                r=[]
                while c is not None: r.append(c); c=prev[c]
                return r[::-1]
            for d in AXES:
                q=add(c,d)
                if q not in prev and self.libre(c,q): prev[q]=c; file.append(q)
        raise ValueError("Pas de passage entre les volumes : prévoir des ouvertures")

    def appui_naturel(self,case,face,grav):
        s=self.cases[case].surface(face)
        support=dot(grav,mul(face,-1))
        return bool(s and s.ferme and support>=.05*G
                    and norme(sub(grav,mul(face,-support)))<=.3*G)

