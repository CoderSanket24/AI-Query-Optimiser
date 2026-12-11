// Archived evaluation results. These are offline experiments, not live-session metrics.
export const liveAb = {
  title: 'Randomized live A/B — B2 checkpoint',
  queries: 56,
  templates: 14,
  blocks: 3,
  speedup: 1.063,
  queryCi: [0.9792, 1.1740],
  templateCi: [0.9944, 1.1535],
  wins: 5,
  ties: 46,
  losses: 5,
  source: 'ai_engine/eval/results/live_ab_report_B2.md',
};

export const nestedEvaluation = {
  title: 'Filtered nested table-set holdout',
  queries: 56,
  methods: [
    {
      name: 'PPO policy + nested cost guard',
      speedup: 0.9635,
      queryCi: [0.8785, 1.0404],
      templateCi: [0.8656, 1.0480],
      wins: 1,
      ties: 52,
      losses: 3,
      worstSlowdown: 7.1549,
    },
    {
      name: 'PostgreSQL default',
      speedup: 1.0000,
      queryCi: [1.0000, 1.0000],
      templateCi: [1.0000, 1.0000],
      wins: 0,
      ties: 56,
      losses: 0,
      worstSlowdown: 1.0000,
    },
    {
      name: 'heur_large',
      speedup: 0.7893,
      queryCi: [0.6749, 0.9113],
      templateCi: [0.6271, 0.9627],
      wins: 1,
      ties: 43,
      losses: 12,
      worstSlowdown: 10.0282,
    },
    {
      name: 'heur_large + nested cost guard',
      speedup: 0.9543,
      queryCi: [0.8830, 0.9978],
      templateCi: [0.8750, 1.0000],
      wins: 0,
      ties: 54,
      losses: 2,
      worstSlowdown: 7.1549,
    },
  ],
  source: 'ai_engine/retrain/nested_cv_filtered_report.md',
};

export const explainabilityChecks = {
  sampleOrder: ['ci', 'n', 't'],
  features: [
    { name: 'log_row_count', value: 0.2917705099 },
    { name: 'row_density', value: 0.2631810675 },
    { name: 'log_page_count', value: 0.2626063267 },
    { name: 'avg_row_width_norm', value: 0.1833608498 },
    { name: 'log_col_count', value: 0.1742089192 },
    { name: 'log_table_size_bytes', value: 0.1319496155 },
  ],
  gradientShapRankStability: 1.0,
  statePerturbationRankStability: 0.96120301,
  counterfactual: {
    from: 'ci → n → t',
    to: 'ci → t → n',
    feature: 'title.avg_row_width_norm',
    before: 0.62550336,
    after: 0.51230061,
  },
  source: 'ai_engine/xai/explain_checks_report.md and counterfactual_report.md',
};
