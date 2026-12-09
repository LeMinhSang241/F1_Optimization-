import type {CarState,ReplayFrame} from '../types';
const finite=(value:unknown):value is number=>typeof value==='number'&&Number.isFinite(value);
const terminal=(status:unknown)=>['finished','completed','dnf','cancelled'].includes(String(status));
const clamp=(value:number,min:number,max:number)=>Math.max(min,Math.min(max,value));
export function shortestAngle(from:number,to:number):number{return Math.atan2(Math.sin(to-from),Math.cos(to-from));}
/** Upper bound timestamp search, O(log n). Frames must be monotonic, as persisted by the engine. */
export function frameIndexAtTime(frames:ReplayFrame[],time_s:number):number{if(!frames.length)return -1;let low=0,high=frames.length;while(low<high){const mid=(low+high)>>>1;if(frames[mid].time_s<=time_s)low=mid+1;else high=mid;}return Math.max(0,low-1);}
/** Interpolates continuous telemetry only; race results and discrete transitions are never invented. */
export function sampleReplayAtTime(frames:ReplayFrame[],time_s:number):ReplayFrame|null{
 if(!frames.length)return null;const time=finite(time_s)?clamp(time_s,frames[0].time_s,frames[frames.length-1].time_s):frames[0].time_s;const index=frameIndexAtTime(frames,time),left=frames[index],right=frames[index+1];
 if(!right||time===left.time_s||right.time_s<=left.time_s)return {time_s:time,cars:left.cars.map(car=>({...car}))};const weight=(time-left.time_s)/(right.time_s-left.time_s),byId=new Map(right.cars.map(car=>[car.id,car]));
 const cars=left.cars.map(car=>{const next=byId.get(car.id);if(!next||terminal(car.status))return {...car};const state:CarState={...car};for(const key of ['x_m','y_m','speed_mps','tyre_age_laps','wear','grip','slip_rad','total_progress_m'] as const){if(finite(car[key])&&finite(next[key]))state[key]=car[key]+(next[key]-car[key])*weight;}
 if(finite(car.heading_rad)&&finite(next.heading_rad))state.heading_rad=car.heading_rad+shortestAngle(car.heading_rad,next.heading_rad)*weight;
 // A wrapped progress value cannot be reconstructed without track length; keep it at its left sample across a lap boundary.
 if(car.lap===next.lap&&next.progress_m>=car.progress_m)state.progress_m=car.progress_m+(next.progress_m-car.progress_m)*weight;
 if(car.lap===next.lap&&finite(car.gap_s)&&finite(next.gap_s))state.gap_s=car.gap_s+(next.gap_s-car.gap_s)*weight;
 return state;});return {time_s:time,cars};
}
export function advancePlayback(time_s:number,delta_s:number,speed:number,end_s:number):{time_s:number;ended:boolean}{const end=finite(end_s)?Math.max(0,end_s):0;const time=finite(time_s)?clamp(time_s,0,end):0;const delta=finite(delta_s)?Math.max(0,delta_s):0;const rate=finite(speed)?Math.max(0,speed):0;const next=Math.min(end,time+delta*rate);return {time_s:next,ended:next>=end};}
export function replayTrail(frames:ReplayFrame[],time_s:number,duration_s=10,stride=2):ReplayFrame[]{if(!frames.length)return [];const start=frameIndexAtTime(frames,time_s-duration_s),end=frameIndexAtTime(frames,time_s);const result:ReplayFrame[]=[];for(let i=start;i<=end;i+=Math.max(1,stride)){if(frames[i].time_s>=time_s-duration_s&&frames[i].time_s<=time_s)result.push(frames[i]);}return result;}
