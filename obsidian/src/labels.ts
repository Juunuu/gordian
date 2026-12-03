/** Deterministic screen-space annotation placement; coordinates are CSS pixels.
 * Graph geometry is read-only. Labels may disappear, never move graph nodes. */
export type Rect = { x: number; y: number; w: number; h: number };
export type Segment = { x: number; y: number; X: number; Y: number };
export type Candidate = { key: string; x: number; y: number; radius: number; w: number; h: number; priority: number; region: boolean };
export type Placement = Rect & { slot: number; leader?: Segment };
export const compactName = (name: string) => name.replace(/^workspace\s*·\s*/i, '');
export const intersects = (a: Rect,b: Rect) => a.x < b.x+b.w && a.x+a.w > b.x && a.y < b.y+b.h && a.y+a.h > b.y;
const pad = (r: Rect,n: number): Rect => ({x:r.x-n,y:r.y-n,w:r.w+2*n,h:r.h+2*n});
const area = (r: Rect) => r.w*r.h;
const within = (r: Rect,w: number,h: number) => r.x>=4 && r.y>=4 && r.x+r.w<=w-4 && r.y+r.h<=h-4;
/** Length of the sampled dependency segment inside a rectangle (Liang–Barsky). */
export function crossing(s: Segment,r: Rect): number {
    const dx=s.X-s.x,dy=s.Y-s.y;
    let lo=0,hi=1;
    for(const [p,q] of [[-dx,s.x-r.x],[dx,r.x+r.w-s.x],[-dy,s.y-r.y],[dy,r.y+r.h-s.y]]) {
        if(p===0) { if(q<0) return 0; continue; }
        const t=q/p;
        if(p<0) lo=Math.max(lo,t); else hi=Math.min(hi,t);
        if(lo>=hi) return 0;
    }
    return (hi-lo)*Math.hypot(dx,dy);
}
type Obstacle = { rect: Rect; edge?: Segment };
/** Bounded viewport grid: candidates only examine nearby geometry. */
class Grid {
    private cells=new Map<number,Obstacle[]>();
    private columns:number;
    constructor(private width:number,private height:number) { this.columns=Math.ceil(width/48)+1; }
    private visit(r:Rect,fn:(key:number)=>void) {
        if(r.x+r.w<0 || r.y+r.h<0 || r.x>this.width || r.y>this.height) return;
        const a=Math.floor(Math.max(0,r.x)/48), b=Math.floor(Math.min(this.width,r.x+r.w)/48);
        const c=Math.floor(Math.max(0,r.y)/48), d=Math.floor(Math.min(this.height,r.y+r.h)/48);
        for(let y=c;y<=d;y++) for(let x=a;x<=b;x++) fn(y*this.columns+x);
    }
    add(o:Obstacle) { this.visit(o.rect,k=>{ let cell=this.cells.get(k); if(!cell) this.cells.set(k,cell=[]); cell.push(o); }); }
    nearby(r:Rect) { const found=new Set<Obstacle>(); this.visit(r,k=>{ for(const o of this.cells.get(k)??[]) found.add(o); }); return found; }
}
const directions = [[0,1],[0,-1],[1,0],[-1,0],[1,1],[-1,1],[1,-1],[-1,-1]] as const;
function slotRect(c:Candidate,slot:number):Rect {
    const [dx,dy]=directions[slot%8], gap=(c.region?8:6)+(slot>=8?18:0);
    // Cardinal/diagonal directions place the nearest edge outside the core.
    const distance=c.radius+gap;
    return {x:Math.round(c.x+(dx?dx*(distance+c.w/2):0)-c.w/2),
            y:Math.round(c.y+(dy?dy*(distance+c.h/2):0)-c.h/2),w:c.w,h:c.h};
}
function leader(c:Candidate,r:Rect):Segment|undefined {
    if(c.region) return;
    const X=Math.max(r.x,Math.min(r.x+r.w,c.x)),Y=Math.max(r.y,Math.min(r.y+r.h,c.y));
    const dx=X-c.x,dy=Y-c.y,d=Math.hypot(dx,dy);
    if(d<c.radius+13) return;
    return {x:c.x+dx*(c.radius+2)/d,y:c.y+dy*(c.radius+2)/d,X,Y};
}
export function placeLabels(candidates:readonly Candidate[],hard:readonly Rect[],edges:readonly Segment[],
                            width:number,height:number,previous:ReadonlyMap<string,Placement>):Map<string,Placement> {
    const grid=new Grid(width,height);
    for(const rect of hard) grid.add({rect});
    for(const edge of edges) grid.add({edge,rect:{x:Math.min(edge.x,edge.X)-2,y:Math.min(edge.y,edge.Y)-2,w:Math.abs(edge.X-edge.x)+4,h:Math.abs(edge.Y-edge.y)+4}});
    const result=new Map<string,Placement>();
    // The occupied text area, not a fixed number of labels, limits density.
    const available=Math.max(0,width*height);
    const budget=available*.10;
    let used=0;
    const ordered=[...candidates].sort((a,b)=>b.priority-a.priority || Number(previous.has(b.key))-Number(previous.has(a.key)) || a.key.localeCompare(b.key));
    for(const c of ordered) {
        const important=c.priority>=80;
        // A selected community may highlight many files; only the actual
        // hovered annotation may exceed the density budget.
        if(c.priority<100 && used+area(c)>budget) continue;
        let best:Placement|undefined,bestScore=Infinity,old:Placement|undefined,oldScore=Infinity;
        const oldSlot=previous.get(c.key)?.slot;
        for(let slot=0;slot<16;slot++) {
            const r=slotRect(c,slot);
            if(!within(r,width,height)) continue;
            const test=pad(r,2);
            let ink=0,blocked=false;
            for(const o of grid.nearby(test)) {
                if(!intersects(test,o.rect)) continue;
                if(!o.edge) { blocked=true; break; }
                ink+=crossing(o.edge,test);
            }
            if(blocked || (!important && ink>Math.max(18,c.w*.42))) continue;
            // Prefer near, stable placements; avoid text on busy dependency paths.
            const preference=c.region ? (slot%8===1?0:slot%8===0?2:4) : (slot%8===0?0:slot%8===1?1:3);
            const score=ink*.8+preference+(slot>=8?14:0);
            const p={...r,slot,leader:leader(c,r)};
            if(score<bestScore) { bestScore=score; best=p; }
            if(slot===oldSlot) { old=p; oldScore=score; }
        }
        const p=old && oldScore<=bestScore+8?old:best;
        if(!p) continue;
        result.set(c.key,p); grid.add({rect:pad(p,2)}); used+=area(p);
    }
    return result;
}

/** Show the deepest useful regional captions, not every nested boundary.
 * An ancestor is useful only when it still directly contains visible files. */
export function regionalLabels(groups:readonly {key:string;side:string;level:number;members:readonly string[]}[],
                               files:readonly {side:string;id:string}[]):Set<string> {
    const deepest=new Map<string,string>();
    for(const g of [...groups].sort((a,b)=>a.level-b.level))
        for(const id of g.members) { const k=g.side+':'+id; if(!deepest.has(k)) deepest.set(k,g.key); }
    const counts=new Map<string,number>();
    for(const f of files) { const k=deepest.get(f.side+':'+f.id); if(k) counts.set(k,(counts.get(k)??0)+1); }
    return new Set(groups.filter(g=>(counts.get(g.key)??0)>=Math.max(1,Math.ceil(g.members.length/3))).map(g=>g.key));
}
