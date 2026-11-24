export type JsonRecord = Record<string, unknown>;
export type Compound = 'Soft'|'Medium'|'Hard';
export type ModelMode = 'analytical'|'track_based'|'full_2d';
export type Pace = 'balanced'|'push'|'save';
export type Solver = 'daga'|'sga'|'greedy'|'dp';
export type RacingLine = 'center'|'balanced'|'late_apex';
export type Strategy = [Compound, number][];
export interface Scenario extends JsonRecord {
  model_profile:string; model_mode:ModelMode; race_mode:'ghost'|'arena'; track_id:string;
  total_laps:number; temperature_c:number; environment_seed:number; pit_loss_s:number|null;
  timestep_s:number; sample_interval_s:number; max_time_s?:number|null; dirty_air:boolean;
  collisions:boolean; off_track:boolean; random_sc:boolean; events:RaceEvent[];
  vehicle:JsonRecord; rules:{min_stops:number;max_stops:number;min_stint_length:number;min_compounds:number;[key:string]:unknown};
  model_overrides?:JsonRecord; track_geometry?:TrackGeometry; pit_service_s?:number|null;
}
export interface RaceEvent extends JsonRecord {kind:string;time_s?:number;start_s?:number;duration_s?:number;temperature_c?:number;car_id?:string;lap?:number;message?:string}
export interface CarConfig extends JsonRecord {id:string;name:string;color:string;strategy?:Strategy;solver?:Solver;pace:Pace;racing_line:RacingLine;replan:boolean;optimizer_seed:number}
export interface OptimizerConfig extends JsonRecord {population:number;generations:number;evaluation_budget:number|null;adaptive:boolean;chaos:boolean;split_merge:boolean;physics_repair:boolean}
export interface ModelProfile extends JsonRecord {id:string;circuit?:string;total_laps?:number;pit_loss?:number;compounds:Record<string,{t_base:number;d1:number;d2:number;l_max:number;[key:string]:unknown}>;provenance?:JsonRecord;alpha_fuel?:number;gamma_track?:number;t_ref?:number}
export interface TrackGeometry extends JsonRecord {id:string;name:string;length_m:number;points:[number,number][];width_m?:number;pit_path?:[number,number][]|JsonRecord;provenance?:JsonRecord}
export interface TrackEntry extends JsonRecord {id:string;name:string;length_m?:number;country?:string;provenance?:JsonRecord}
export interface Catalog {tracks:TrackEntry[];models:ModelProfile[];pace_presets:unknown;vehicle_presets?:unknown;racing_lines:string[];defaults:Scenario;capabilities:JsonRecord}
export interface CarState extends JsonRecord {id:string;name?:string;color?:string;x_m:number;y_m:number;heading_rad:number;speed_mps:number;lap:number;progress_m:number;compound?:string;tyre_age_laps?:number;wear?:number;grip?:number;pit_state?:string;status?:string;rank?:number;gap_s?:number|null;slip_rad?:number}
export interface ReplayFrame {time_s:number;cars:CarState[]}
export interface LeaderEntry extends JsonRecord {id:string;name?:string;color?:string;status:string;race_time_s:number|null;completed_laps:number;stops:number;compound?:string;violations?:unknown[]}
export interface ReplayChunk {index:number;frame_count:number;first_time_s:number;last_time_s:number}
export interface ReplayManifest {frame_count:number;first_time_s:number|null;last_time_s:number|null;chunks:ReplayChunk[];complete:boolean}
export interface RaceResult extends JsonRecord {id?:string;schema_version:number;model_mode:string;race_mode:string;track:TrackGeometry;frames:ReplayFrame[];leaderboard:LeaderEntry[];lap_records:JsonRecord[];stint_records:JsonRecord[];events:RaceEvent[];diagnostics:JsonRecord;configuration:{scenario:Scenario;cars:CarConfig[]};summary:JsonRecord;optimization?:JsonRecord;replay_manifest?:ReplayManifest}
export interface Job {id:string;kind:string;status:string;progress:JsonRecord;created_at:string;error?:string|null;result?:unknown;experiment_id?:string;campaign_id?:string}
export interface ExperimentEntry extends JsonRecord {id:string;status?:string;created_at?:string;total_runs?:number;completed_runs?:number;spec?:JsonRecord;plan?:JsonRecord;progress?:JsonRecord}
export interface RunResult extends JsonRecord {id:string;status:string;solver:string;pace:string;racing_line:string;track_id:string;model_profile:string;model_mode:string;optimizer_seed:number;environment_seed:number;cohort_id:string;config_hash:string;strategy:Strategy;race_time_s:number|null;objective_value:number|null;runtime_s:number|null;evaluation_count:number;optimality_gap_pct:number|null;reference_type?:string;violations:unknown[];history:JsonRecord;lap_records:JsonRecord[];stint_records:JsonRecord[];events:RaceEvent[];manifest:JsonRecord;replay?:RaceResult;error?:string|null}
export interface ExperimentDetail {experiment:ExperimentEntry;runs:RunResult[];summary:JsonRecord;comparisons:JsonRecord[]}
export interface ExperimentPlan extends JsonRecord {total_runs:number;warnings:string[];estimated_evaluations:number;preview:JsonRecord[]}
export interface Setup {scenario:Scenario;cars:CarConfig[];optimizer:OptimizerConfig}
export const DEFAULT_SCENARIO:Scenario={model_profile:'synthetic_generic',model_mode:'full_2d',race_mode:'ghost',track_id:'monza',total_laps:5,temperature_c:30,environment_seed:42,pit_loss_s:null,timestep_s:0.05,sample_interval_s:0.5,dirty_air:true,collisions:false,off_track:false,random_sc:false,events:[],vehicle:{},rules:{min_stops:1,max_stops:3,min_stint_length:1,min_compounds:2}};
export const DEFAULT_OPTIMIZER:OptimizerConfig={population:20,generations:10,evaluation_budget:null,adaptive:true,chaos:true,split_merge:true,physics_repair:true};
export const DEFAULT_CARS:CarConfig[]=[{id:'daga-balanced',name:'DAGA / balanced',color:'#b6f36b',solver:'daga',pace:'balanced',racing_line:'balanced',replan:false,optimizer_seed:42},{id:'sga-push',name:'SGA / push',color:'#72c6f5',solver:'sga',pace:'push',racing_line:'late_apex',replan:false,optimizer_seed:42},{id:'greedy-save',name:'Greedy / save',color:'#eaac77',solver:'greedy',pace:'save',racing_line:'center',replan:false,optimizer_seed:42}];
export const isRecord=(value:unknown):value is JsonRecord=>Boolean(value)&&typeof value==='object'&&!Array.isArray(value);
export const finite=(value:unknown):value is number=>typeof value==='number'&&Number.isFinite(value);
export const activeJob=(job:Job|null|undefined)=>Boolean(job&&['queued','running','cancelling'].includes(job.status));
export const errorText=(error:unknown)=>error instanceof Error?error.message:String(error);
export function formatTime(value:unknown, decimals=2):string {if(!finite(value))return '—';if(value<60)return `${value.toFixed(decimals)}s`;const minutes=Math.floor(value/60);return `${minutes}:${(value%60).toFixed(decimals).padStart(3+decimals,'0')}`;}
export function pretty(value:unknown):string{return JSON.stringify(value,null,2)??'';}
