import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import {
  fetchFilters,
  fetchJobs,
  getDefaultMobileApiUrl,
} from "@/services/api";
import {
  countActiveFilters,
  createInitialFilters,
  filterAndSortPreviewJobs,
  mapSortForTab,
} from "@/services/filters";
import {
  CANDIDATE_LEVELS,
  SAMPLE_CATEGORIES,
  SAMPLE_FILTER_OPTIONS,
  SAMPLE_HEALTH,
  SAMPLE_JOBS,
} from "@/services/sampleData";
import { getJobPlatforms, isSafeHttpUrl } from "@/services/url";
import { getUpcomingDeadlineReminders } from "@/services/notifications";
import { isNewJob, type JobSummary } from "@/types/job";

test("fetchFilters requests GET /filters and returns parsed options", async () => {
  const calls: string[] = [];
  const originalFetch = globalThis.fetch;
  const payload = {
    platforms: [
      { name: "Youthall", count: 5 },
      { name: "Toptalent", count: 2 },
    ],
    cities: ["Ankara", "İstanbul"],
    work_models: ["Hibrit", "Ofiste"],
    job_types: ["Stajyer"],
    sort_options: ["newest", "deadline_asc", "deadline_desc", "company_asc"],
  };

  globalThis.fetch = (async (input: RequestInfo | URL) => {
    calls.push(String(input));
    return new Response(JSON.stringify(payload), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    });
  }) as typeof fetch;

  try {
    const res = await fetchFilters("http://127.0.0.1:8000/");
    assert.deepEqual(calls, ["http://127.0.0.1:8000/filters"]);
    assert.deepEqual(res, payload);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("fetchJobs serializes platform, sort, and days properly for active and expired tabs", async () => {
  const calls: string[] = [];
  const originalFetch = globalThis.fetch;
  const emptyPage = {
    total: 0,
    page: 1,
    limit: 20,
    total_pages: 0,
    has_next: false,
    items: [],
  };

  globalThis.fetch = (async (input: RequestInfo | URL) => {
    calls.push(String(input));
    return new Response(JSON.stringify(emptyPage), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    });
  }) as typeof fetch;

  try {
    await fetchJobs({
      baseUrl: "http://127.0.0.1:8000",
      tab: "active",
      department: "Bilgisayar & Yazılım",
      city: "İstanbul",
      includeNationwide: false,
      workModel: "Hibrit",
      jobType: "Stajyer",
      candidate_level: "Stajyer",
      platform: "Toptalent",
      sort: "deadline_asc",
      days: 7,
      q: "python",
      page: 2,
      limit: 15,
    });

    const activeUrl = new URL(calls[0]);
    assert.equal(activeUrl.pathname, "/jobs");
    assert.equal(activeUrl.searchParams.get("platform"), "Toptalent");
    assert.equal(activeUrl.searchParams.get("candidate_level"), "Stajyer");
    assert.equal(activeUrl.searchParams.get("sort"), "deadline_asc");
    assert.equal(activeUrl.searchParams.get("days"), null);
    assert.equal(activeUrl.searchParams.get("include_nationwide"), "false");
    assert.equal(activeUrl.searchParams.get("page"), "2");

    await fetchJobs({
      baseUrl: "http://127.0.0.1:8000",
      tab: "expired",
      candidate_level: "Genç Yetenek / Program",
      platform: "Youthall",
      sort: "expired_desc",
      days: 14,
    });

    const expiredUrl = new URL(calls[1]);
    assert.equal(expiredUrl.pathname, "/jobs/expired");
    assert.equal(expiredUrl.searchParams.get("candidate_level"), "Genç Yetenek / Program");
    assert.equal(expiredUrl.searchParams.get("platform"), "Youthall");
    assert.equal(expiredUrl.searchParams.get("sort"), "expired_desc");
    assert.equal(expiredUrl.searchParams.get("days"), "14");
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("fetchJobs throws on HTTP errors", async () => {
  const originalFetch = globalThis.fetch;
  globalThis.fetch = (async () =>
    new Response("Internal Error", { status: 500 })) as typeof fetch;
  try {
    await assert.rejects(
      () => fetchJobs({ baseUrl: "http://127.0.0.1:8000", tab: "active" }),
      /HTTP 500/
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("getDefaultMobileApiUrl switches between android emulator and ios/default", () => {
  const g = globalThis as { __RN_MOCK_PLATFORM__?: { OS: string } };
  if (g.__RN_MOCK_PLATFORM__) {
    g.__RN_MOCK_PLATFORM__.OS = "android";
    assert.equal(getDefaultMobileApiUrl(), "http://10.0.2.2:8000");
    g.__RN_MOCK_PLATFORM__.OS = "ios";
    assert.equal(getDefaultMobileApiUrl(), "http://127.0.0.1:8000");
  } else {
    assert.equal(getDefaultMobileApiUrl(), "http://127.0.0.1:8000");
  }
});

test("isSafeHttpUrl allows http/https and blocks unsafe or malformed URLs", () => {
  assert.equal(isSafeHttpUrl("https://www.youthall.com/tr/jobs/1"), true);
  assert.equal(isSafeHttpUrl("http://192.168.1.10:8000"), true);
  assert.equal(isSafeHttpUrl("  https://toptalent.co/ilan  "), true);
  assert.equal(isSafeHttpUrl("javascript:alert(1)"), false);
  assert.equal(isSafeHttpUrl("data:text/html,<script>"), false);
  assert.equal(isSafeHttpUrl("file:///etc/passwd"), false);
  assert.equal(isSafeHttpUrl("tel:+905551112233"), false);
  assert.equal(isSafeHttpUrl("not-a-url"), false);
  assert.equal(isSafeHttpUrl(""), false);
  assert.equal(isSafeHttpUrl(null), false);
});

test("getJobPlatforms merges primary and unique alternate platforms", () => {
  assert.deepEqual(
    getJobPlatforms({
      source_platform: "Youthall",
      alternate_sources: [
        { platform: "Toptalent", url: "https://toptalent.co/1" },
        { platform: "Youthall", url: "https://youthall.com/dup" },
      ],
    }),
    ["Youthall", "Toptalent"]
  );
});

test("filter helpers map sort on tab switch, count active filters, and filter preview jobs", () => {
  assert.equal(mapSortForTab("newest", "expired"), "expired_desc");
  assert.equal(mapSortForTab("expired_desc", "active"), "newest");
  assert.equal(mapSortForTab("deadline_asc", "expired"), "deadline_asc");
  assert.equal(mapSortForTab("company_asc", "active"), "company_asc");

  const activeFilters = createInitialFilters("active");
  assert.equal(countActiveFilters(activeFilters, "active"), 0);
  assert.equal(
    countActiveFilters({ ...activeFilters, platform: "Toptalent", sort: "company_asc" }, "active"),
    2
  );

  const expiredFilters = createInitialFilters("expired");
  assert.equal(countActiveFilters(expiredFilters, "expired"), 0);
  assert.equal(countActiveFilters({ ...expiredFilters, days: 7 }, "expired"), 1);

  const toptalentJobs = filterAndSortPreviewJobs(
    SAMPLE_JOBS,
    { ...activeFilters, platform: "Toptalent" },
    "active",
    ""
  );
  assert.equal(toptalentJobs.length, 1);
  assert.equal(toptalentJobs[0].id, 102);

  const expired7 = filterAndSortPreviewJobs(
    SAMPLE_JOBS,
    { ...expiredFilters, days: 7 },
    "expired",
    "",
    Date.parse("2026-12-07T00:00:00Z")
  );
  assert.equal(expired7.length, 0);

  const expired14 = filterAndSortPreviewJobs(
    SAMPLE_JOBS,
    { ...expiredFilters, days: 14 },
    "expired",
    "",
    Date.parse("2026-12-07T00:00:00Z")
  );
  assert.equal(expired14.length, 1);
  assert.equal(expired14[0].id, 109);
});

test("sampleData consistency and typo fix", () => {
  assert.equal(SAMPLE_JOBS[0].title, "A Yetenek 3.0 Genç Yetenek Programı");
  const activeCount = SAMPLE_JOBS.filter((j) => j.is_active).length;
  const expiredCount = SAMPLE_JOBS.filter((j) => !j.is_active).length;
  assert.equal(SAMPLE_HEALTH.active_jobs, activeCount);
  assert.equal(SAMPLE_HEALTH.expired_jobs, expiredCount);
  assert.equal(SAMPLE_HEALTH.total_jobs, SAMPLE_JOBS.length);
  assert.equal(SAMPLE_CATEGORIES.total_active_jobs, activeCount);
  const sumCatCounts = SAMPLE_CATEGORIES.categories.reduce((acc, c) => acc + c.count, 0);
  assert.equal(sumCatCounts, activeCount);
  assert.ok(SAMPLE_FILTER_OPTIONS.platforms.length >= 2);
  assert.ok(SAMPLE_FILTER_OPTIONS.sort_options.includes("newest"));
});

test("ThemeContext defaults to system and app.json assets exist", () => {
  const mobileRoot = fs.existsSync(path.join(process.cwd(), "app.json"))
    ? process.cwd()
    : path.join(process.cwd(), "mobile");
  const themeSrc = fs.readFileSync(
    path.join(mobileRoot, "src/theme/ThemeContext.tsx"),
    "utf8"
  );
  assert.match(themeSrc, /useState<ThemeMode>\("system"\)/);

  const appJson = JSON.parse(
    fs.readFileSync(path.join(mobileRoot, "app.json"), "utf8")
  );
  assert.equal(appJson.expo.userInterfaceStyle, "automatic");
  for (const rel of [
    appJson.expo.icon,
    appJson.expo.splash?.image,
    appJson.expo.android?.adaptiveIcon?.foregroundImage,
    appJson.expo.web?.favicon,
  ]) {
    assert.ok(rel && fs.existsSync(path.join(mobileRoot, rel)), `Missing asset: ${rel}`);
  }
});

test("mobile Kariyer.net preview, Istanbul sides, and detail applied tracking sync", () => {
  const kariyerJobs = filterAndSortPreviewJobs(
    SAMPLE_JOBS,
    { ...createInitialFilters("active"), platform: "Kariyer.net" },
    "active",
    ""
  );
  assert.equal(kariyerJobs.length, 1);
  assert.equal(kariyerJobs[0].id, 104);

  assert.ok(SAMPLE_FILTER_OPTIONS.cities.includes("İstanbul (Anadolu)"));
  assert.ok(SAMPLE_FILTER_OPTIONS.cities.includes("İstanbul (Avrupa)"));

  const mobileRoot = fs.existsSync(path.join(process.cwd(), "app.json"))
    ? process.cwd()
    : path.join(process.cwd(), "mobile");
  const detailSrc = fs.readFileSync(path.join(mobileRoot, "app/job/[id].tsx"), "utf8");
  assert.ok(detailSrc.includes("appliedMap"));
  assert.ok(detailSrc.includes("toggleApplied"));
});

test("isNewJob returns true only for active jobs with created_at within 24 hours", () => {
  const now = Date.parse("2026-12-15T12:00:00Z");
  const baseJob: JobSummary = {
    ...SAMPLE_JOBS[0],
    is_active: true,
    scraped_at: "2026-12-15T11:30:00Z",
    created_at: "2026-12-15T11:00:00Z",
  };

  assert.equal(isNewJob(baseJob, now), true);
  assert.equal(
    isNewJob({ ...baseJob, created_at: "2026-12-14T12:00:00Z" }, now),
    true
  );
  assert.equal(
    isNewJob({ ...baseJob, created_at: "2026-12-14T11:59:59Z" }, now),
    false
  );
  assert.equal(isNewJob({ ...baseJob, is_active: false }, now), false);
  // Must not fall back to scraped_at when created_at is null/invalid
  assert.equal(isNewJob({ ...baseJob, created_at: null }, now), false);
  assert.equal(isNewJob({ ...baseJob, created_at: undefined }, now), false);
  assert.equal(isNewJob({ ...baseJob, created_at: "not-a-timestamp" }, now), false);
  assert.equal(
    isNewJob({ ...baseJob, created_at: "2026-12-15T12:05:00Z" }, now),
    false
  );
});

test("Paket A mobile contracts: persistent filters, notes, hidden jobs, and Yeni badge", () => {
  const mobileRoot = fs.existsSync(path.join(process.cwd(), "app.json"))
    ? process.cwd()
    : path.join(process.cwd(), "mobile");

  const bookmarksSrc = fs.readFileSync(
    path.join(mobileRoot, "src/context/BookmarksContext.tsx"),
    "utf8"
  );
  const cardSrc = fs.readFileSync(
    path.join(mobileRoot, "src/components/JobCard.tsx"),
    "utf8"
  );
  const exploreSrc = fs.readFileSync(
    path.join(mobileRoot, "app/(tabs)/index.tsx"),
    "utf8"
  );
  const detailSrc = fs.readFileSync(
    path.join(mobileRoot, "app/job/[id].tsx"),
    "utf8"
  );

  assert.ok(bookmarksSrc.includes("staj-radar-mobile-notes"));
  assert.ok(bookmarksSrc.includes("staj-radar-mobile-hidden"));
  assert.ok(bookmarksSrc.includes("setJobNote"));
  assert.ok(bookmarksSrc.includes("hideJob"));
  assert.ok(bookmarksSrc.includes("unhideJob"));
  assert.ok(bookmarksSrc.includes("clearHiddenJobs"));

  assert.ok(cardSrc.includes("isNewJob(job)"));
  assert.ok(cardSrc.includes("Yeni"));
  assert.ok(cardSrc.includes("Notlu"));
  assert.ok(cardSrc.includes("eye-off-outline"));

  assert.ok(exploreSrc.includes("staj-radar-mobile-filters"));
  assert.ok(exploreSrc.includes("hiddenMap"));
  assert.ok(exploreSrc.includes("Geri getir"));

  assert.ok(detailSrc.includes("Kişisel Notum"));
  assert.ok(detailSrc.includes("Yalnızca bu cihazda saklanır"));
  assert.ok(detailSrc.includes("Notu temizle"));
  assert.ok(detailSrc.includes("Son Başvuru:"));
});

test("Paket B upcoming deadline reminders and mobile notification wiring", () => {
  const now = Date.parse("2026-12-15T10:00:00Z");
  const savedMap = {
    1: {
      job: { ...SAMPLE_JOBS[0], id: 1, is_active: true, application_deadline: "15.12.2026" },
      status: "saved" as const,
      savedAt: "2026-12-10T10:00:00Z",
    },
    2: {
      job: { ...SAMPLE_JOBS[1], id: 2, is_active: true, application_deadline: "17.12.2026" },
      status: "saved" as const,
      savedAt: "2026-12-10T10:00:00Z",
    },
    3: {
      job: { ...SAMPLE_JOBS[2], id: 3, is_active: true, application_deadline: "16.12.2026" },
      status: "saved" as const,
      savedAt: "2026-12-10T10:00:00Z",
    },
    4: {
      job: { ...SAMPLE_JOBS[3], id: 4, is_active: true, application_deadline: "25.12.2026" },
      status: "saved" as const,
      savedAt: "2026-12-10T10:00:00Z",
    },
  };
  const appliedMap = {
    3: savedMap[3],
  };

  const reminders = getUpcomingDeadlineReminders(savedMap, appliedMap, now);
  assert.deepEqual(
    reminders.map((r) => [r.job.id, r.urgencyLabel]),
    [
      [1, "Bugün son gün"],
      [2, "2 gün kaldı"],
    ]
  );

  const mobileRoot = fs.existsSync(path.join(process.cwd(), "app.json"))
    ? process.cwd()
    : path.join(process.cwd(), "mobile");
  const exploreSrc = fs.readFileSync(path.join(mobileRoot, "app/(tabs)/index.tsx"), "utf8");
  const layoutSrc = fs.readFileSync(path.join(mobileRoot, "app/_layout.tsx"), "utf8");
  assert.ok(exploreSrc.includes("NotificationPromptCard"));
  assert.ok(layoutSrc.includes("NotificationsProvider"));
});

test("mobile detail screen falls back to cached saved or applied job when fetch fails", () => {
  const mobileRoot = fs.existsSync(path.join(process.cwd(), "app.json"))
    ? process.cwd()
    : path.join(process.cwd(), "mobile");
  const detailSrc = fs.readFileSync(path.join(mobileRoot, "app/job/[id].tsx"), "utf8");
  assert.ok(detailSrc.includes("savedMapRef.current[jobId]?.job"));
  assert.ok(detailSrc.includes("appliedMapRef.current[jobId]?.job"));
});

test("candidate_level filter options, active count, preview filtering, and fetchJobs omission", async () => {
  assert.deepEqual(CANDIDATE_LEVELS, [
    "Stajyer",
    "Mezun / Çalışan",
    "Genç Yetenek / Program",
  ]);
  assert.deepEqual(SAMPLE_FILTER_OPTIONS.candidate_levels, CANDIDATE_LEVELS);
  for (const job of SAMPLE_JOBS) {
    assert.ok(
      job.candidate_level && CANDIDATE_LEVELS.includes(job.candidate_level),
      `Missing/invalid candidate_level on sample job ${job.id}`
    );
  }

  const base = createInitialFilters("active");
  assert.equal(base.candidateLevel, "");
  assert.equal(countActiveFilters(base, "active"), 0);
  assert.equal(
    countActiveFilters({ ...base, candidateLevel: "Stajyer" }, "active"),
    1
  );
  assert.equal(
    countActiveFilters(
      { ...base, candidateLevel: "Genç Yetenek / Program", platform: "Youthall" },
      "active"
    ),
    2
  );

  const internJobs = filterAndSortPreviewJobs(
    SAMPLE_JOBS,
    { ...base, candidateLevel: "Stajyer" },
    "active",
    ""
  );
  assert.deepEqual(
    internJobs.map((j) => j.id).sort((a, b) => a - b),
    [102, 103]
  );

  const talentProgramJobs = filterAndSortPreviewJobs(
    SAMPLE_JOBS,
    { ...base, candidateLevel: "Genç Yetenek / Program" },
    "active",
    ""
  );
  assert.deepEqual(
    talentProgramJobs.map((j) => j.id).sort((a, b) => a - b),
    [101, 104]
  );

  const graduateJobs = filterAndSortPreviewJobs(
    SAMPLE_JOBS,
    { ...base, candidateLevel: "Mezun / Çalışan" },
    "active",
    ""
  );
  assert.equal(graduateJobs.length, 0);

  const calls: string[] = [];
  const originalFetch = globalThis.fetch;
  globalThis.fetch = (async (input: RequestInfo | URL) => {
    calls.push(String(input));
    return new Response(
      JSON.stringify({
        total: 0,
        page: 1,
        limit: 20,
        total_pages: 0,
        has_next: false,
        items: [],
      }),
      { status: 200, headers: { "Content-Type": "application/json" } }
    );
  }) as typeof fetch;

  try {
    await fetchJobs({
      baseUrl: "http://127.0.0.1:8000",
      tab: "active",
      candidate_level: "   ",
    });
    const url = new URL(calls[0]);
    assert.equal(url.searchParams.get("candidate_level"), null);
  } finally {
    globalThis.fetch = originalFetch;
  }
});
