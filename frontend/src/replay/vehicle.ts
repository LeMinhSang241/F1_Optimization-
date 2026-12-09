/* Adapted from TrafficJudge App.tsx drawVehicleBody (MIT).
 * Copyright (c) 2026 TrafficJudge contributors. Full license: public/THIRD_PARTY_NOTICES.txt.
 * The reference body faces +local Y. Renderer rotates -heading_rad - π/2 for SI world +X.
 */
export function vehicleRotation(heading_rad:number):number{return -heading_rad-Math.PI/2;}
export function drawVehicleBody(ctx:CanvasRenderingContext2D,color:string,length:number,width:number){const radius=width*.14;
 ctx.fillStyle=color;ctx.strokeStyle='rgba(0,0,0,.78)';ctx.lineWidth=1;ctx.beginPath();ctx.roundRect(-width/2,-length/2,width,length,radius);ctx.fill();ctx.stroke();
 ctx.save();ctx.beginPath();ctx.roundRect(-width/2,-length/2,width,length,radius);ctx.clip();
 ctx.fillStyle='rgba(255,255,255,.18)';ctx.fillRect(-width*.30,-length*.10,width*.60,length*.30);
 ctx.fillStyle='rgba(190,230,255,.82)';ctx.fillRect(-width*.34,length*.16,width*.68,length*.20);
 ctx.fillStyle='rgba(190,230,255,.48)';ctx.fillRect(-width*.30,-length*.34,width*.60,length*.16);
 ctx.fillStyle='rgba(255,245,190,.98)';ctx.fillRect(-width*.42,length*.42,width*.26,length*.05);ctx.fillRect(width*.16,length*.42,width*.26,length*.05);
 ctx.fillStyle='rgba(255,60,60,.95)';ctx.fillRect(-width*.42,-length*.47,width*.22,length*.05);ctx.fillRect(width*.20,-length*.47,width*.22,length*.05);
 ctx.restore();
}
