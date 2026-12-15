Date: December 15, 2026
To: The Editor-in-Chief, *Expert Systems with Applications* (Elsevier)
Subject: Manuscript Submission — *Formula One Pit-Stop and Tyre Strategy: Exact Dynamic Programming versus an Adaptive Genetic Algorithm with Safety-Car Re-planning*

Dear Editor-in-Chief,

Please find enclosed our manuscript entitled **"Formula One Pit-Stop and Tyre Strategy: Exact Dynamic Programming versus an Adaptive Genetic Algorithm with Safety-Car Re-planning"** by Le Minh Sang, Vo Hoang Thong, Bui Minh Khang, Nguyen Nhat Sang, and Nguyen Minh Quoc, submitted for consideration for publication in *Expert Systems with Applications*.

In motorsport operations research and intelligent transportation decision-support systems, pit-stop and tyre-compound allocation under stochastic disruptions remains a challenging sequential combinatorial problem. Existing studies either rely on complex stochastic race simulators without exact global optimality bounds or evaluate evolutionary heuristics against restricted baselines without isolating physical model calibration errors.

In this paper, we establish a transparent, reproducible analytical benchmarking framework using cleaned official timing and weather telemetry from the 2023 Italian (Monza) and British (Silverstone) Grands Prix via FastF1. Specifically, our work provides four main contributions:

1. **Closed-form $O(K)$ analytical evaluator:** By applying Faulhaber's power-sum identities to a quadratic tyre-degradation model with fuel burn-off, track-rubber evolution, and thermal rescaling, we evaluate candidate strategies in $O(K)$ time rather than $O(N)$ lap-by-lap summation.
2. **Exact Bellman DP ground truth & parity-matched GA audit:** We compute provably optimal strategies via backward dynamic programming (DP) to audit our Diversity-Driven Adaptive Genetic Algorithm (DAGA-F1). Crucially, we show that while DAGA-F1 significantly outperforms a restricted one-stop baseline GA ($p = 9.77 \times 10^{-4}$), granting a standard GA the same multi-stop representation and physics-guided repair operator eliminates the performance gap on static single-car landscapes.
3. **Millisecond safety-car warm-start re-planning:** We demonstrate a warm-start re-optimization mechanism triggered upon Safety Car deployment that freezes completed laps and re-optimizes remaining stints within 3–4 ms—well within a single racing lap.
4. **Objective fidelity audit against real race telemetry:** We quantify systematic lap-time offsets ($+2.21$ to $+2.33\text{ s}$ at Monza) between the nominal analytical model and cleaned Grand Prix laps, establishing clear calibration guidelines for future multi-car extensions.

We confirm that this manuscript is original, has not been published previously, and is not under consideration for publication elsewhere. All authors have read and approved the final version of the manuscript and have no conflicts of interest to disclose.

Thank you for your time and consideration.

Sincerely,  
**Le Minh Sang** (Corresponding Author)  
Faculty of Data Science, University of Information Technology  
Vietnam National University Ho Chi Minh City, Ho Chi Minh City, Vietnam  
Email: sangleminh2007@gmail.com