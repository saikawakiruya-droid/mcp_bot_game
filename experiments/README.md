# 試算・試作のコード(調査の段階)

ゲームを決める前の調査で、サブエージェントが書いた使い捨てのコード。製品のコードではない。結果の報告は `docs/research/` にある。単語ベクトル・仮想環境・大きな結果のデータは含めていない(再実行で作り直す)。

| フォルダ | 内容 | 報告 |
|---|---|---|
| sim_concepts_a/ | 1組目の案(プリズム・ガーデン・水路回し・星輪・重力の井戸)のシミュレーター | docs/research/reviews/2026-10-25_review_game_concepts_simulation.md |
| sim_concepts_b/ | 2組目の案(言葉の陣取り・法典の苗床・公開審問)のシミュレーター | docs/research/reviews/2026-10-25_review_game_concepts_b_simulation.md |
| screen_trials/ | 画面の候補16種の試作と計測 | docs/research/2026-10-25_research_screen_trials.md |
| mcp_live_check/ | MCP の接続確認用のサーバーと自己テストのクライアント | docs/research/2026-10-26_mcp_live_check.md |
| debate_sims/ | ゲームの討論で、推す担当(cg_sim: 法典の苗床、orrery_sim: 星輪)と反対・検証の担当(critique_game)が書いた試算 | docs/debates/2026-10-27_game_choice/ |
| playtest_prism/、playtest_inquiry/、playtest_orrery/ | 3案の最小エンジンと MCP サーバー、Claude Code に打たせた実戦の試験(ログは含めない) | docs/research/2026-10-27_playtest_*.md |
| engine_balance/ | 製品のエンジン(`src/prism_garden/`)での練習用ボットの総当たり(2試合1組) | docs/research/2026-10-27_engine_balance.md |
