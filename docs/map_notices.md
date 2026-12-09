# Track data notices and provenance

The offline map catalog includes all 40 valid closed LineString features from [bacinger/f1-circuits](https://github.com/bacinger/f1-circuits), pinned to [revision 8094e957b8d6aa8b9f4510c93968556cccd30e02](https://github.com/bacinger/f1-circuits/tree/8094e957b8d6aa8b9f4510c93968556cccd30e02). The revision was resolved through the public GitHub API and its feature collection/license inspected as untrusted data. No upstream code was executed. The raw source is cached offline and parser/geometry bounds, source/feature/geometry SHA256 checksums and failure records are retained.

* Source GeoJSON SHA256: `7dcd3b9a5fe25b46c7ea276ea513475854a4187cebcf4384f9cd9a3465deee55`
* Upstream license SHA256: `f093960027c8ebcc3220000b8316ec29cc6f9149b7625ebad02524bf44ebf2f3`
* 40 imported / 40 source features, 0 rejected in the pinned import.
* Refresh is explicit and accepts only the audited revision/checksum. Normal catalog operations use no network.

## MIT notice — Tomislav Bacinger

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

## Scope of transformation and limits

Source coordinates are retained in their original ordered route topology and projected to local metres; normalized caches add an arc-length-resampled representation, heading/curvature estimates, default width, estimated offset racing lines and an estimated pit branch. These additions are project estimates, not upstream measurements. Start vertex and direction are source first-point/order **unverified**, lengths are projection-derived and may differ from published official lengths, and altitude/elevation/banking are not simulated. No official or survey-grade geometry or calibration is claimed. Suzuka's crossing retains route order; no global polygon repair joins the overpass branches.

The upstream README states that these data are unofficial and not approved or endorsed by Formula One Licensing B.V.; F1, FORMULA ONE, FORMULA 1, FIA FORMULA ONE WORLD CHAMPIONSHIP, GRAND PRIX and related marks belong to their respective owners. This project likewise does not imply association or endorsement. Upstream acknowledges an initial Google Maps collection and Wikipedia circuit information; that upstream provenance is preserved, not asserted independently verified here.
