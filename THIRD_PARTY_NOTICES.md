# Third-party notices

## Circuit geometry — bacinger/f1-circuits

Public source: <https://github.com/bacinger/f1-circuits>.
Pinned revision: `8094e957b8d6aa8b9f4510c93968556cccd30e02`.
Source collection, full license and upstream README are preserved under
[data/tracks/upstream](data/tracks/upstream/); each normalized cached geometry
records source/feature/geometry checksums and projection assumptions in the catalog.
The import is **not** a surveyed centerline, correct pit-lane map, verified start
line or proof of tyre/vehicle calibration. Width/pit/racing-line approximations
are estimated separately and labelled.

Copyright (c) 2019-2025 Tomislav Bacinger

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

## TrafficJudge dashboard/replay design reference

Local source inspected: `/home/hexx/traffic-light-control-online-judge`.
Replay time controls, Canvas camera/pan/zoom/minimap and dashboard/leaderboard
patterns informed the original F1 frontend. The rounded vehicle body, windows,
headlights and rear lights in `frontend/src/replay/vehicle.ts` are adapted from
TrafficJudge `src/App.tsx` drawVehicleBody (lines 943–1011); orientation is adjusted
for recorded SI headings. No TrafficJudge authentication, Supabase, contest
datasets or judge/submission execution subsystem is included.
The following MIT attribution is retained for referenced/adapted patterns/code.

MIT License

Copyright (c) 2026 TrafficJudge contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

## Runtime dependencies

React/React DOM, Vite, TypeScript, lucide-react, NumPy, SciPy, FastAPI,
Starlette, Uvicorn, Pydantic, pandas, PyArrow and Matplotlib retain their own
upstream licenses. Python plotting/data/web/training dependencies are isolated
in optional extras. Dependency lockfiles document selected versions; they do
not replace upstream package license files. FastF1 is optional and no race data
is redistributed as part of this checkout.
