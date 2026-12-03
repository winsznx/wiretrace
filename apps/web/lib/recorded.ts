/**
 * Values shown on the landing page, copied from real recorded runs. Each entry names its run so
 * the claim can be traced back to stored evidence. Update them only from new real runs.
 */
export const RECORDED = {
  hosted: {
    runId: "b3ad06af-9a38-47aa-b392-57ec31f918c8",
    date: "Dec 3, 2026",
    kiro: "Kiro CLI 3.8.1",
    platform: "Linux x86_64, hosted worker",
    scenario: "Slow startup and a short connection timeout",
    referenceMs: 12138,
    kiroMs: 9707,
    pairs: "2 of 2",
  },
  local: {
    runId: "22a5a973-c43e-441e-9825-372da060a2fb",
    date: "Dec 2, 2026",
    kiro: "Kiro CLI 3.8.1",
    platform: "macOS arm64",
    removed: 4,
    original: 5,
    kept: "timeout",
    repairFrom: 3000,
    repairTo: 60000,
    verified: "2 of 2",
    bundleFiles: 13,
  },
} as const;
