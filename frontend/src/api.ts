import type {Catalog, ExperimentDetail, ExperimentEntry, ExperimentPlan, Job, JsonRecord, RaceResult, ReplayFrame, RunResult, Setup, TrackGeometry} from './types';
export class ApiError extends Error {constructor(message:string,public status:number){super(message);this.name='ApiError';}}
export async function request<T>(path:string,body?:unknown,signal?:AbortSignal):Promise<T>{
  const response=await fetch(`/api${path}`,{method:body===undefined?'GET':'POST',headers:{Accept:'application/json',...(body===undefined?{}:{'Content-Type':'application/json'})},...(body===undefined?{}:{body:JSON.stringify(body)}),signal});
  const data:unknown=await response.json().catch(()=>null);
  if(!response.ok){const record=data as {detail?:unknown;error?:unknown}|null;const detail=record?.detail??record?.error;const message=Array.isArray(detail)?detail.map(item=>`${Array.isArray(item.loc)?item.loc.join('.')+': ':''}${item.msg??JSON.stringify(item)}`).join('\n'):typeof detail==='string'?detail:detail?JSON.stringify(detail):`Request failed (${response.status})`;throw new ApiError(message,response.status);}
  return data as T;
}
const id=(value:string)=>encodeURIComponent(value);
export const api={
  health:(signal?:AbortSignal)=>request<{status:string;version:string}>('/health',undefined,signal),
  campaignPresets:()=>request<{presets:{id:string;spec:JsonRecord}[];remote_submission_enabled:false}>('/campaigns/presets'),
  campaignPreview:(spec:JsonRecord)=>request<JsonRecord>('/campaigns/preview',{spec}),
  startCampaign:(spec:JsonRecord,workers:number)=>request<{job_id:string;campaign_id:string}>('/campaigns',{spec,workers}),
  campaigns:()=>request<{campaigns:JsonRecord[]}>('/campaigns'),
  campaign:(campaign_id:string)=>request<JsonRecord>(`/campaigns/${id(campaign_id)}`),
  prepareKaggle:(spec:JsonRecord,shards:number)=>request<{bundle_id:string;download_url:string;campaign_id:string;submitted:false;note:string}>('/campaigns/kaggle/prepare',{spec,shards}),
  catalog:(signal?:AbortSignal)=>request<Catalog>('/catalog',undefined,signal),
  track:(track_id:string,signal?:AbortSignal)=>request<TrackGeometry>(`/tracks/${id(track_id)}`,undefined,signal),
  validateTrack:(geometry:unknown)=>request<TrackGeometry>('/tracks/validate',geometry),
  runLab:(setup:Setup)=>request<{job_id:string}>('/lab/run',setup),
  jobs:()=>request<{jobs:Job[]}>('/jobs'),
  job:(job_id:string,signal?:AbortSignal)=>request<Job>(`/jobs/${id(job_id)}`,undefined,signal),
  cancel:(job_id:string)=>request<Job>(`/jobs/${id(job_id)}/cancel`,{}),
  labRuns:()=>request<{runs:JsonRecord[]}>('/lab/runs'),
  labRun:(run_id:string)=>request<RaceResult>(`/lab/runs/${id(run_id)}?frames=false`),
  labChunk:(run_id:string,index:number,signal?:AbortSignal)=>request<{index:number;frames:ReplayFrame[]}>(`/lab/runs/${id(run_id)}/chunks/${index}`,undefined,signal),
  preview:(spec:JsonRecord)=>request<ExperimentPlan>('/experiments/preview',{spec}),
  startExperiment:(spec:JsonRecord,workers=2)=>request<{job_id:string;experiment_id:string}>('/experiments',{spec,workers}),
  experiments:()=>request<{experiments:ExperimentEntry[]}>('/experiments'),
  experiment:(experiment_id:string)=>request<ExperimentDetail>(`/experiments/${id(experiment_id)}`),
  resume:(experiment_id:string,workers=2)=>request<{job_id:string;experiment_id:string}>(`/experiments/${id(experiment_id)}/resume`,{workers}),
  run:(experiment_id:string,run_id:string)=>request<RunResult>(`/experiments/${id(experiment_id)}/runs/${id(run_id)}`),
  exportUrl:(experiment_id:string,format:string)=>`/api/experiments/${id(experiment_id)}/export?format=${id(format)}`,
  plotUrl:(experiment_id:string,kind:string,format:string,cohort_id?:string)=>`/api/experiments/${id(experiment_id)}/plot?kind=${id(kind)}&format=${id(format)}${cohort_id?`&cohort_id=${id(cohort_id)}`:''}`,
};
export function downloadJson(name:string,payload:unknown){const url=URL.createObjectURL(new Blob([JSON.stringify(payload,null,2)],{type:'application/json'}));const anchor=document.createElement('a');anchor.href=url;anchor.download=name;anchor.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
export async function importJson(file:File):Promise<unknown>{if(file.size>2_000_000)throw new Error('JSON imports must be smaller than 2 MB.');return JSON.parse(await file.text());}
