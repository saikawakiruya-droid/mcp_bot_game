# エンジンのバランス確認

製品のエンジン `src/prism_garden/` で、練習用ボットの総当たりを2試合1組で回すスクリプト。報告は [docs/research/2026-10-27_engine_balance.md](../../docs/research/2026-10-27_engine_balance.md)。

```
python -B experiments/engine_balance/run.py --pairs 300 --procs 2
python -B experiments/engine_balance/run.py --pairs 300 --seed0 1300 --bots look,look20 --no-self --out experiments/engine_balance/results_look_seed1300
```

- `--procs` は 2 が上限(同じ PC で別の計測が動くため)
- 結果: `results_seed1000/`(全組、seed 1000〜1299)、`results_look_seed1300/`(look 対 look20、seed 1300〜1599)。`summary.md` は表、`summary.json` は同じ数値
