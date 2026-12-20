import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";

import { fetchFilters, fetchJobs, safeHttpUrl } from "../src/lib/api";
import {
  AuthApiError,
  GRADE_LEVEL_OPTIONS,
  fetchCurrentUser,
  fetchSyncedState,
  isValidTurkishPhone,
  loginAccount,
  logoutAccount,
  mergeSyncedState,
  pushSyncedState,
  registerAccount,
  type UserSyncPayload,
} from "../src/lib/auth";
import {
  filterAndSortJobs,
  getJobPlatforms,
  getSortOptionsForTab,
  mapSortForTab,
  mergeRefreshedSavedMap,
} from "../src/lib/jobFilters";
import {
  CANDIDATE_LEVELS,
  DEPARTMENTS,
  SAMPLE_FILTERS,
  SAMPLE_JOBS,
} from "../src/lib/sampleData";
import { isNewJob, type JobDetail, type JobSummary, type SavedJobEntry } from "../src/types/job";

const WEB_ROOT = fs.existsSync(path.join(process.cwd(), "src/app/page.tsx"))
  ? process.cwd()
  : path.resolve(process.cwd(), "web");

test("safeHttpUrl permits only http/https URLs", () => {
  assert.equal(safeHttpUrl("https://youthall.com/jobs/1"), "https://youthall.com/jobs/1");
  assert.equal(safeHttpUrl("http://127.0.0.1:8000"), "http://127.0.0.1:8000/");
  assert.equal(safeHttpUrl("javascript:alert(1)"), "#");
  assert.equal(safeHttpUrl("data:text/html,hi"), "#");
  assert.equal(safeHttpUrl(""), "#");
  assert.equal(safeHttpUrl(null), "#");
  assert.equal(safeHttpUrl("not-a-url"), "#");
});

test("fetchFilters calls GET /filters and parses response", async () => {
  const originalFetch = globalThis.fetch;
  let capturedUrl = "";

  globalThis.fetch = (async (input: RequestInfo | URL) => {
    capturedUrl = String(input);
    return new Response(JSON.stringify(SAMPLE_FILTERS), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    });
  }) as typeof fetch;

  try {
    const res = await fetchFilters("http://127.0.0.1:8000/");
    assert.equal(capturedUrl, "http://127.0.0.1:8000/filters");
    assert.ok(res.platforms.length >= 2);
    assert.ok(res.sort_options.includes("newest"));
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("fetchJobs serializes platform, sort, and days only on expired tab", async () => {
  const originalFetch = globalThis.fetch;
  const requests: string[] = [];

  globalThis.fetch = (async (input: RequestInfo | URL) => {
    requests.push(String(input));
    return new Response(
      JSON.stringify({ total: 0, page: 1, limit: 18, total_pages: 0, has_next: false, items: [] }),
      { status: 200, headers: { "Content-Type": "application/json" } }
    );
  }) as typeof fetch;

  try {
    await fetchJobs(
      {
        tab: "active",
        department: "Bilgisayar & Yazılım",
        city: "İstanbul",
        include_nationwide: false,
        work_model: "Hibrit",
        job_type: "Stajyer",
        platform: "Toptalent",
        sort: "deadline_asc",
        days: 14,
        q: "python",
        page: 2,
        limit: 18,
      },
      "http://127.0.0.1:8000"
    );

    await fetchJobs(
      {
        tab: "expired",
        platform: "Youthall",
        sort: "expired_desc",
        days: 7,
      },
      "http://127.0.0.1:8000"
    );

    const activeUrl = new URL(requests[0]);
    assert.equal(activeUrl.pathname, "/jobs");
    assert.equal(activeUrl.searchParams.get("department"), "Bilgisayar & Yazılım");
    assert.equal(activeUrl.searchParams.get("city"), "İstanbul");
    assert.equal(activeUrl.searchParams.get("include_nationwide"), "false");
    assert.equal(activeUrl.searchParams.get("work_model"), "Hibrit");
    assert.equal(activeUrl.searchParams.get("job_type"), "Stajyer");
    assert.equal(activeUrl.searchParams.get("platform"), "Toptalent");
    assert.equal(activeUrl.searchParams.get("sort"), "deadline_asc");
    assert.equal(activeUrl.searchParams.get("q"), "python");
    assert.equal(activeUrl.searchParams.get("page"), "2");
    assert.equal(activeUrl.searchParams.get("days"), null);

    const expiredUrl = new URL(requests[1]);
    assert.equal(expiredUrl.pathname, "/jobs/expired");
    assert.equal(expiredUrl.searchParams.get("platform"), "Youthall");
    assert.equal(expiredUrl.searchParams.get("sort"), "expired_desc");
    assert.equal(expiredUrl.searchParams.get("days"), "7");
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("mapSortForTab and getSortOptionsForTab map active/expired sorts cleanly", () => {
  assert.equal(mapSortForTab("newest", "expired"), "expired_desc");
  assert.equal(mapSortForTab("expired_desc", "active"), "newest");
  assert.equal(mapSortForTab("expired_desc", "saved"), "newest");
  assert.equal(mapSortForTab("expired_desc", "applied"), "newest");
  assert.equal(mapSortForTab("deadline_asc", "expired"), "deadline_asc");
  assert.equal(mapSortForTab("deadline_asc", "applied"), "deadline_asc");
  assert.equal(mapSortForTab("company_asc", "active"), "company_asc");

  assert.deepEqual(getSortOptionsForTab("expired"), [
    "expired_desc",
    "deadline_desc",
    "deadline_asc",
    "company_asc",
  ]);
  assert.ok(getSortOptionsForTab("active").includes("newest"));
  assert.ok(getSortOptionsForTab("applied").includes("newest"));
});

test("getJobPlatforms returns unique primary + alternate platforms", () => {
  const platforms = getJobPlatforms({
    source_platform: "Youthall",
    alternate_sources: [
      { platform: "Toptalent", url: "https://toptalent.co/a" },
      { platform: "Youthall", url: "https://youthall.com/a" },
    ],
  });
  assert.deepEqual(platforms, ["Youthall", "Toptalent"]);
});

test("filterAndSortJobs filters saved jobs by department, city boundaries, platform, search, and sorts", () => {
  const sample: JobSummary[] = [
    {
      ...SAMPLE_JOBS[0],
      id: 1,
      company_name: "Zeta",
      location: "Safranbolu",
      source_platform: "Youthall",
      alternate_sources: [{ platform: "Toptalent", url: "https://toptalent.co/1" }],
      application_deadline: "25.12.2026",
    },
    {
      ...SAMPLE_JOBS[1],
      id: 2,
      company_name: "Alfa",
      location: "Bolu",
      source_platform: "Youthall",
      alternate_sources: [],
      application_deadline: "15.12.2026",
    },
    {
      ...SAMPLE_JOBS[2],
      id: 3,
      company_name: "Beta",
      location: "Tüm Türkiye",
      source_platform: "Toptalent",
      alternate_sources: [],
      application_deadline: null,
    },
  ];

  // City token boundary: "Bolu" should match id 2 (+ id 3 when includeNationwide=true) and NOT "Safranbolu"
  const boluWithNationwide = filterAndSortJobs(sample, {
    city: "Bolu",
    includeNationwide: true,
  });
  assert.deepEqual(
    boluWithNationwide.map((j) => j.id),
    [3, 2]
  );

  const boluStrict = filterAndSortJobs(sample, {
    city: "Bolu",
    includeNationwide: false,
  });
  assert.deepEqual(
    boluStrict.map((j) => j.id),
    [2]
  );

  // Platform filter matches both primary and alternate_sources
  const toptalentJobs = filterAndSortJobs(sample, {
    platform: "Toptalent",
    sort: "company_asc",
  });
  assert.deepEqual(
    toptalentJobs.map((j) => j.id),
    [3, 1]
  );

  // Deadline sorting puts nulls last
  const deadlineAsc = filterAndSortJobs(sample, { sort: "deadline_asc" });
  assert.deepEqual(
    deadlineAsc.map((j) => j.id),
    [2, 1, 3]
  );
});

test("mergeRefreshedSavedMap preserves user status/savedAt and keeps 404 entries safely", () => {
  const prev: Record<number, SavedJobEntry> = {
    101: {
      job: { ...SAMPLE_JOBS[0], is_active: true, application_deadline: "21.12.2026" },
      status: "interview",
      savedAt: "2026-12-01T10:00:00Z",
    },
    102: {
      job: { ...SAMPLE_JOBS[1], is_active: true },
      status: "applied",
      savedAt: "2026-12-02T10:00:00Z",
    },
  };

  const updatedDetail: JobDetail = {
    ...SAMPLE_JOBS[0],
    is_active: false,
    expired_at: "2026-12-10T00:00:00Z",
    application_deadline: "22.12.2026",
    alternate_sources: [{ platform: "Toptalent", url: "https://toptalent.co/101" }],
  };

  const results: PromiseSettledResult<JobDetail>[] = [
    { status: "fulfilled", value: updatedDetail },
    { status: "rejected", reason: new Error("HTTP 404") },
  ];

  const merged = mergeRefreshedSavedMap(prev, results);
  assert.equal(merged[101].status, "interview");
  assert.equal(merged[101].savedAt, "2026-12-01T10:00:00Z");
  assert.equal(merged[101].job.is_active, false);
  assert.equal(merged[101].job.application_deadline, "22.12.2026");
  assert.equal(merged[101].job.alternate_sources?.[0]?.platform, "Toptalent");
  assert.equal(merged[102].status, "applied");
  assert.equal(merged[102].job.is_active, true);
});

test("sampleData and landing copy consistency checks", () => {
  assert.equal(DEPARTMENTS.length, 14);
  for (const job of SAMPLE_JOBS) {
    assert.ok(!job.title.includes("a Yetenek 3.0"), `Typo found in sample job ${job.id}`);
  }

  const pageSrc = fs.readFileSync(path.join(WEB_ROOT, "src/app/page.tsx"), "utf8");
  const layoutSrc = fs.readFileSync(path.join(WEB_ROOT, "src/app/layout.tsx"), "utf8");
  assert.ok(!pageSrc.includes("a Yetenek 3.0"), "Typo 'a Yetenek 3.0' still in page.tsx");
  assert.ok(!pageSrc.includes("11 bölüm kuralına"));
  assert.ok(!pageSrc.includes("11 üniversite bölümü için"));
  assert.ok(!pageSrc.includes("11 Bölüm Kategorisi"));
  assert.ok(!layoutSrc.includes("11 üniversite bölümüne"));
});

test("mobile filter-sidebar CSS and JobExplorer toggle contract", () => {
  const css = fs.readFileSync(path.join(WEB_ROOT, "src/styles/globals.css"), "utf8");
  const explorer = fs.readFileSync(
    path.join(WEB_ROOT, "src/components/app/JobExplorer.tsx"),
    "utf8"
  );

  assert.ok(css.includes(".mobile-filter-toggle"));
  assert.ok(css.includes(".filter-sidebar.filter-sidebar--open"));
  assert.match(css, /@media \(max-width: 960px\)[\s\S]*?\.filter-sidebar\s*\{\s*display:\s*none;/);
  assert.ok(!explorer.includes("style={{ display: mobileFiltersOpen"));
  assert.ok(explorer.includes("filter-sidebar--open"));
  assert.ok(explorer.includes("aria-expanded={mobileFiltersOpen}"));
});

test("root page opens JobExplorer directly without landing chrome", () => {
  const pageSrc = fs.readFileSync(path.join(WEB_ROOT, "src/app/page.tsx"), "utf8");
  const explorerSrc = fs.readFileSync(
    path.join(WEB_ROOT, "src/components/app/JobExplorer.tsx"),
    "utf8"
  );
  assert.ok(pageSrc.includes("JobExplorer"));
  assert.ok(!pageSrc.includes("LandingNav"));
  assert.ok(!pageSrc.includes("HeroPreview"));
  assert.ok(!explorerSrc.includes(">Tanıtım<"));
  assert.ok(!explorerSrc.includes("app-nav-pills"));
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
  // Must not fall back to scraped_at when created_at is missing or invalid
  assert.equal(isNewJob({ ...baseJob, created_at: null }, now), false);
  assert.equal(isNewJob({ ...baseJob, created_at: undefined }, now), false);
  assert.equal(isNewJob({ ...baseJob, created_at: "invalid-date" }, now), false);
  // Future timestamps should not count as new
  assert.equal(
    isNewJob({ ...baseJob, created_at: "2026-12-15T12:05:00Z" }, now),
    false
  );
});

test("Paket A web contracts: badge--new, persistent filters, ?ilan= link, notes, and hidden jobs", () => {
  const css = fs.readFileSync(path.join(WEB_ROOT, "src/styles/globals.css"), "utf8");
  const cardSrc = fs.readFileSync(
    path.join(WEB_ROOT, "src/components/app/JobCard.tsx"),
    "utf8"
  );
  const drawerSrc = fs.readFileSync(
    path.join(WEB_ROOT, "src/components/app/JobDetailDrawer.tsx"),
    "utf8"
  );
  const explorerSrc = fs.readFileSync(
    path.join(WEB_ROOT, "src/components/app/JobExplorer.tsx"),
    "utf8"
  );

  assert.ok(css.includes(".badge--new"));
  assert.ok(css.includes(".badge--note"));
  assert.ok(css.includes(".hidden-jobs-bar"));
  assert.ok(cardSrc.includes("isNewJob(job)"));
  assert.ok(cardSrc.includes("badge--new"));
  assert.ok(cardSrc.includes("Notlu"));
  assert.ok(cardSrc.includes('data-tooltip="İlgilenmiyorum (Gizle)"'));

  assert.ok(drawerSrc.includes("/?ilan="));
  assert.ok(drawerSrc.includes("Paylaşım linki kopyala"));
  assert.ok(drawerSrc.includes("Link kopyalandı"));
  assert.ok(drawerSrc.includes("Orijinal İlanda Başvur"));
  assert.ok(drawerSrc.includes("Kişisel Notum"));
  assert.ok(drawerSrc.includes("Yalnızca bu cihazda saklanır"));
  assert.ok(drawerSrc.includes("Notu temizle"));

  assert.ok(explorerSrc.includes("staj-radar-web-filters"));
  assert.ok(explorerSrc.includes("staj-radar-web-notes"));
  assert.ok(explorerSrc.includes("staj-radar-web-hidden"));
  assert.ok(explorerSrc.includes("window.history.replaceState"));
  assert.ok(explorerSrc.includes('searchParams.get("ilan")'));
  assert.ok(explorerSrc.includes("Gizlenenleri geri getir"));
});

test("filterAndSortJobs sorts saved jobs newest-saved first regardless of id, scraped_at, or is_active", () => {
  const sample: JobSummary[] = [
    {
      ...SAMPLE_JOBS[0],
      id: 300,
      is_active: true,
      scraped_at: "2026-12-20T12:00:00Z",
    },
    {
      ...SAMPLE_JOBS[1],
      id: 100,
      is_active: false,
      scraped_at: "2026-12-01T12:00:00Z",
    },
    {
      ...SAMPLE_JOBS[2],
      id: 200,
      is_active: true,
      scraped_at: "2026-12-10T12:00:00Z",
    },
  ];

  const sorted = filterAndSortJobs(sample, {
    sort: "newest",
    savedAtById: {
      300: "2026-12-20T10:00:00Z",
      200: "2026-12-20T11:00:00Z",
      100: "2026-12-20T12:00:00Z",
    },
  });

  assert.deepEqual(
    sorted.map((j) => j.id),
    [100, 200, 300]
  );
});

test("fetchJobs serializes candidate_level when provided and omits it when empty", async () => {
  const originalFetch = globalThis.fetch;
  const requests: string[] = [];

  globalThis.fetch = (async (input: RequestInfo | URL) => {
    requests.push(String(input));
    return new Response(
      JSON.stringify({ total: 0, page: 1, limit: 18, total_pages: 0, has_next: false, items: [] }),
      { status: 200, headers: { "Content-Type": "application/json" } }
    );
  }) as typeof fetch;

  try {
    await fetchJobs(
      {
        tab: "active",
        candidate_level: "Genç Yetenek / Program",
      },
      "http://127.0.0.1:8000"
    );
    await fetchJobs(
      {
        tab: "active",
        candidate_level: "",
      },
      "http://127.0.0.1:8000"
    );
    await fetchJobs(
      {
        tab: "expired",
        candidate_level: "Mezun / Çalışan",
      },
      "http://127.0.0.1:8000"
    );

    const withLevelUrl = new URL(requests[0]);
    assert.equal(withLevelUrl.searchParams.get("candidate_level"), "Genç Yetenek / Program");

    const emptyLevelUrl = new URL(requests[1]);
    assert.equal(emptyLevelUrl.searchParams.has("candidate_level"), false);

    const expiredLevelUrl = new URL(requests[2]);
    assert.equal(expiredLevelUrl.pathname, "/jobs/expired");
    assert.equal(expiredLevelUrl.searchParams.get("candidate_level"), "Mezun / Çalışan");
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("filterAndSortJobs filters by candidateLevel cleanly", () => {
  assert.deepEqual(CANDIDATE_LEVELS, [
    "Stajyer",
    "Mezun / Çalışan",
    "Genç Yetenek / Program",
  ]);
  assert.deepEqual(SAMPLE_FILTERS.candidate_levels, CANDIDATE_LEVELS);
  for (const job of SAMPLE_JOBS) {
    assert.ok(
      job.candidate_level && CANDIDATE_LEVELS.includes(job.candidate_level),
      `Sample job ${job.id} missing valid candidate_level`
    );
  }

  const sample: JobSummary[] = [
    { ...SAMPLE_JOBS[0], id: 1, candidate_level: "Genç Yetenek / Program" },
    { ...SAMPLE_JOBS[1], id: 2, candidate_level: "Stajyer" },
    { ...SAMPLE_JOBS[2], id: 3, candidate_level: "Mezun / Çalışan" },
    { ...SAMPLE_JOBS[3], id: 4, candidate_level: null },
  ];

  assert.deepEqual(
    filterAndSortJobs(sample, { candidateLevel: "Stajyer" }).map((j) => j.id),
    [2]
  );
  assert.deepEqual(
    filterAndSortJobs(sample, { candidateLevel: "Mezun / Çalışan" }).map((j) => j.id),
    [3]
  );
  assert.deepEqual(
    filterAndSortJobs(sample, { candidateLevel: "Genç Yetenek / Program" }).map((j) => j.id),
    [1]
  );
  assert.equal(filterAndSortJobs(sample, { candidateLevel: "" }).length, 4);
});

test("GRADE_LEVEL_OPTIONS and isValidTurkishPhone validate Turkish mobile formats", () => {
  assert.deepEqual(GRADE_LEVEL_OPTIONS, [
    "Hazırlık",
    "1. Sınıf",
    "2. Sınıf",
    "3. Sınıf",
    "4. Sınıf",
    "Yüksek Lisans / Doktora",
    "Yeni Mezun",
  ]);

  assert.equal(isValidTurkishPhone("0532 123 45 67"), true);
  assert.equal(isValidTurkishPhone("+90 532 123 45 67"), true);
  assert.equal(isValidTurkishPhone("+90 (532) 123-45-67"), true);
  assert.equal(isValidTurkishPhone("905321234567"), true);
  assert.equal(isValidTurkishPhone("5321234567"), true);
  assert.equal(isValidTurkishPhone("532.123.45.67"), true);

  assert.equal(isValidTurkishPhone(""), false);
  assert.equal(isValidTurkishPhone("   "), false);
  assert.equal(isValidTurkishPhone("0212 123 45 67"), false);
  assert.equal(isValidTurkishPhone("0532 123 45"), false);
  assert.equal(isValidTurkishPhone("0532 123 45 67 89"), false);
  assert.equal(isValidTurkishPhone("+44 532 123 45 67"), false);
  assert.equal(isValidTurkishPhone("0532 abc 45 67"), false);
  assert.equal(isValidTurkishPhone("++905321234567"), false);
});

test("registerAccount and loginAccount send JSON payloads and parse AuthResponse", async () => {
  const originalFetch = globalThis.fetch;
  const captured: Array<{ url: string; method: string; body: string; headers: Headers }> = [];
  const sampleAuth = {
    token: "tok-123",
    user: {
      id: 7,
      email: "deniz@itu.edu.tr",
      display_name: "Deniz Yılmaz",
      phone: "0532 123 45 67",
      university: "İstanbul Teknik Üniversitesi",
      department: "Bilgisayar Mühendisliği",
      grade_level: "3. Sınıf",
      city: "İstanbul",
      created_at: "2026-12-20T12:00:00Z",
    },
  };

  globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
    captured.push({
      url: String(input),
      method: init?.method || "GET",
      body: typeof init?.body === "string" ? init.body : "",
      headers: new Headers(init?.headers),
    });
    const status = String(input).endsWith("/auth/register") ? 201 : 200;
    return new Response(JSON.stringify(sampleAuth), {
      status,
      headers: { "Content-Type": "application/json" },
    });
  }) as typeof fetch;

  try {
    const reg = await registerAccount(
      {
        display_name: "  Deniz Yılmaz  ",
        email: "  deniz@itu.edu.tr  ",
        phone: "  0532 123 45 67  ",
        university: "  İstanbul Teknik Üniversitesi  ",
        department: "  Bilgisayar Mühendisliği  ",
        grade_level: "  3. Sınıf  ",
        city: "  İstanbul  ",
        password: "secretpassword",
      },
      "http://127.0.0.1:8000/"
    );
    assert.equal(reg.token, "tok-123");
    assert.equal(reg.user.email, "deniz@itu.edu.tr");
    assert.equal(reg.user.display_name, "Deniz Yılmaz");
    assert.equal(reg.user.phone, "0532 123 45 67");
    assert.equal(reg.user.university, "İstanbul Teknik Üniversitesi");
    assert.equal(reg.user.department, "Bilgisayar Mühendisliği");
    assert.equal(reg.user.grade_level, "3. Sınıf");
    assert.equal(reg.user.city, "İstanbul");
    assert.equal(captured[0].url, "http://127.0.0.1:8000/auth/register");
    assert.equal(captured[0].method, "POST");
    assert.equal(captured[0].headers.get("content-type"), "application/json");
    assert.deepEqual(JSON.parse(captured[0].body), {
      display_name: "Deniz Yılmaz",
      email: "deniz@itu.edu.tr",
      phone: "0532 123 45 67",
      university: "İstanbul Teknik Üniversitesi",
      department: "Bilgisayar Mühendisliği",
      grade_level: "3. Sınıf",
      city: "İstanbul",
      password: "secretpassword",
    });

    const loggedIn = await loginAccount(
      { email: "deniz@itu.edu.tr", password: "secretpassword" },
      "http://127.0.0.1:8000"
    );
    assert.equal(loggedIn.token, "tok-123");
    assert.equal(captured[1].url, "http://127.0.0.1:8000/auth/login");
    assert.equal(captured[1].method, "POST");
    assert.deepEqual(JSON.parse(captured[1].body), {
      email: "deniz@itu.edu.tr",
      password: "secretpassword",
    });
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("fetchSyncedState, pushSyncedState, and mergeSyncedState send Bearer auth and payloads", async () => {
  const originalFetch = globalThis.fetch;
  const captured: Array<{ url: string; method: string; auth: string | null; body: string }> = [];
  const payload: UserSyncPayload = {
    saved: {
      "1": {
        job: SAMPLE_JOBS[0],
        status: "saved",
        savedAt: "2026-12-20T10:00:00Z",
      },
    },
    applied: {},
    notes: { "1": "Mülakat öncesi Python çalış" },
    hidden: { "2": true },
    filters: {
      department: "Bilgisayar & Yazılım",
      city: "İstanbul",
      includeNationwide: true,
      sort: "newest",
    },
  };
  const syncResp = { ...payload, updated_at: "2026-12-20T12:30:00Z" };

  globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
    const headers = new Headers(init?.headers);
    captured.push({
      url: String(input),
      method: init?.method || "GET",
      auth: headers.get("authorization"),
      body: typeof init?.body === "string" ? init.body : "",
    });
    const url = String(input);
    if (url.endsWith("/auth/me")) {
      return new Response(
        JSON.stringify({
          id: 7,
          email: "deniz@itu.edu.tr",
          display_name: "Deniz",
          created_at: "2026-12-20T10:00:00Z",
        }),
        { status: 200, headers: { "Content-Type": "application/json" } }
      );
    }
    if (url.endsWith("/auth/logout")) {
      return new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }
    return new Response(JSON.stringify(syncResp), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    });
  }) as typeof fetch;

  try {
    const fetched = await fetchSyncedState("my-secret-token", "http://127.0.0.1:8000");
    assert.equal(fetched.updated_at, "2026-12-20T12:30:00Z");
    assert.equal(captured[0].url, "http://127.0.0.1:8000/auth/sync");
    assert.equal(captured[0].method, "GET");
    assert.equal(captured[0].auth, "Bearer my-secret-token");

    const pushed = await pushSyncedState("my-secret-token", payload, "http://127.0.0.1:8000");
    assert.equal(pushed.notes["1"], "Mülakat öncesi Python çalış");
    assert.equal(captured[1].url, "http://127.0.0.1:8000/auth/sync");
    assert.equal(captured[1].method, "PUT");
    assert.equal(captured[1].auth, "Bearer my-secret-token");
    assert.deepEqual(JSON.parse(captured[1].body), payload);

    const merged = await mergeSyncedState("my-secret-token", payload, "http://127.0.0.1:8000");
    assert.equal(merged.hidden["2"], true);
    assert.equal(captured[2].url, "http://127.0.0.1:8000/auth/sync/merge");
    assert.equal(captured[2].method, "POST");
    assert.equal(captured[2].auth, "Bearer my-secret-token");
    assert.deepEqual(JSON.parse(captured[2].body), payload);

    const me = await fetchCurrentUser("my-secret-token", "http://127.0.0.1:8000");
    assert.equal(me.email, "deniz@itu.edu.tr");
    assert.equal(captured[3].url, "http://127.0.0.1:8000/auth/me");
    assert.equal(captured[3].method, "GET");
    assert.equal(captured[3].auth, "Bearer my-secret-token");

    const logoutRes = await logoutAccount("my-secret-token", "http://127.0.0.1:8000");
    assert.equal(logoutRes.ok, true);
    assert.equal(captured[4].url, "http://127.0.0.1:8000/auth/logout");
    assert.equal(captured[4].method, "POST");
    assert.equal(captured[4].auth, "Bearer my-secret-token");
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test("auth helpers parse Turkish backend error detail and preserve HTTP status", async () => {
  const originalFetch = globalThis.fetch;

  globalThis.fetch = (async () => {
    return new Response(
      JSON.stringify({ detail: "E-posta veya şifre hatalı." }),
      { status: 401, headers: { "Content-Type": "application/json" } }
    );
  }) as typeof fetch;

  try {
    await assert.rejects(
      () => loginAccount({ email: "x@y.com", password: "wrongpassword" }, "http://127.0.0.1:8000"),
      (err: unknown) => {
        assert.ok(err instanceof AuthApiError);
        assert.equal(err.status, 401);
        assert.equal(err.message, "E-posta veya şifre hatalı.");
        return true;
      }
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});
