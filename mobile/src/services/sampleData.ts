import type {
  CategoriesResponse,
  FilterOptionsResponse,
  HealthResponse,
  JobDetail,
} from "@/types/job";

export const CITIES = [
  "İstanbul",
  "İstanbul (Anadolu)",
  "İstanbul (Avrupa)",
  "Ankara",
  "İzmir",
  "Kocaeli",
  "Bursa",
  "Adana",
  "Antalya",
  "Eskişehir",
];

export const WORK_MODELS = ["Ofiste", "Hibrit", "Uzaktan"];

export const JOB_TYPES = [
  "Stajyer",
  "Tam Zamanlı",
  "Yarı Zamanlı",
  "Management Trainee",
  "Gönüllü",
  "Dönemsel",
  "Proje Bazlı",
];

export const CANDIDATE_LEVELS = [
  "Stajyer",
  "Mezun / Çalışan",
  "Genç Yetenek / Program",
];

export const ACTIVE_SORT_OPTIONS = [
  "newest",
  "deadline_asc",
  "deadline_desc",
  "company_asc",
] as const;

export const EXPIRED_SORT_OPTIONS = [
  "expired_desc",
  "deadline_desc",
  "deadline_asc",
  "company_asc",
] as const;

export const SAMPLE_JOBS: JobDetail[] = [
  {
    id: 101,
    title: "A Yetenek 3.0 Genç Yetenek Programı",
    company_name: "ASELSAN",
    company_logo_url: null,
    job_url: "https://www.youthall.com",
    location: "Ankara",
    work_model: "Ofiste",
    job_type: "Management Trainee",
    candidate_level: "Genç Yetenek / Program",
    short_summary: "Savunma ve ileri mühendislik projelerinde son sınıf ve yeni mezunlara özel gelişim programı.",
    full_description:
      "ASELSAN bünyesinde yazılım, elektronik tasarım ve sistem mühendisliği ekiplerinde gerçek projelere katılabileceğin aday mühendislik programı.",
    published_at: "01.12.2026",
    application_deadline: "21.12.2026",
    department_category: "Genel / Çok Disiplinli",
    source_department: "Mühendislik & Teknoloji",
    source_platform: "Youthall",
    alternate_sources: [],
    is_active: true,
    expired_at: null,
    scraped_at: "2026-12-07T11:30:00Z",
  },
  {
    id: 102,
    title: "Part-Time Working Student – Software & Cloud",
    company_name: "Siemens",
    company_logo_url: null,
    job_url: "https://www.youthall.com",
    location: "Ankara, İstanbul, Kocaeli",
    work_model: "Hibrit",
    job_type: "Yarı Zamanlı",
    candidate_level: "Stajyer",
    short_summary: "Endüstriyel yazılım ve bulut tabanlı otomasyon ekiplerinde dönem içi yarı zamanlı öğrenci pozisyonu.",
    full_description:
      "Siemens Türkiye Ar-Ge ve yazılım birimlerinde Python, TypeScript ve bulut servisleri üzerine çalışan ürün ekiplerine destek verecek öğrenciler arıyoruz.",
    published_at: "02.12.2026",
    application_deadline: "31.12.2026",
    department_category: "Bilgisayar & Yazılım",
    source_department: "Bilgi Teknolojileri",
    source_platform: "Youthall",
    alternate_sources: [{ platform: "Toptalent", url: "https://toptalent.co" }],
    is_active: true,
    expired_at: null,
    scraped_at: "2026-12-07T11:30:00Z",
  },
  {
    id: 103,
    title: "Burgan Finansal Kiralama Muhasebe Stajyeri",
    company_name: "Burgan Bank",
    company_logo_url: null,
    job_url: "https://www.youthall.com",
    location: "Tüm Türkiye",
    work_model: "Hibrit / Ofiste / Uzaktan",
    job_type: "Stajyer",
    candidate_level: "Stajyer",
    short_summary: "Finansal raporlama, mali analiz ve kiralama operasyonlarında görev alacak uzun dönem stajyer.",
    full_description:
      "Burgan Bank Finansal Kiralama ekibinde bilanço ve finansal raporlama süreçlerini deneyimlemek isteyen İİBF öğrencileri başvurabilir.",
    published_at: "28.11.2026",
    application_deadline: "12.12.2026",
    department_category: "Finans & Ekonomi & İşletme",
    source_department: "Finans & Muhasebe",
    source_platform: "Youthall",
    alternate_sources: [],
    is_active: true,
    expired_at: null,
    scraped_at: "2026-12-07T11:30:00Z",
  },
  {
    id: 104,
    title: "DigiConnect Online Gelişim Programı 2027",
    company_name: "Norm Holding",
    company_logo_url: null,
    job_url: "https://www.kariyer.net",
    location: "Tüm Türkiye",
    work_model: "Uzaktan",
    job_type: "Gönüllü",
    candidate_level: "Genç Yetenek / Program",
    short_summary: "Üretim, dijital dönüşüm ve tedarik zinciri süreçlerini tanıtan çevrimiçi kış dönemi gelişim programı.",
    full_description:
      "Norm Holding yöneticileri ile 4 haftalık çevrimiçi vaka çalışmaları ve fabrika süreç simülasyonları.",
    published_at: "01.12.2026",
    application_deadline: "16.12.2026",
    department_category: "Endüstri & Operasyon",
    source_department: "Üretim & Operasyon",
    source_platform: "Kariyer.net",
    alternate_sources: [],
    is_active: true,
    expired_at: null,
    scraped_at: "2026-12-07T11:30:00Z",
  },
  {
    id: 109,
    title: "Hukuk ve KVKK Uyum Stajyeri",
    company_name: "Gamma Hukuk",
    company_logo_url: null,
    job_url: "https://www.youthall.com",
    location: "Ankara",
    work_model: "Ofiste",
    job_type: "Stajyer",
    candidate_level: "Stajyer",
    short_summary: "Sözleşme inceleme ve kişisel verilerin korunması mevzuatı alanında staj.",
    full_description:
      "Hukuk fakültesi 3. ve 4. sınıf öğrencilerine yönelik şirketler hukuku ve KVKK uyum projeleri stajı.",
    published_at: "10.11.2026",
    application_deadline: "28.11.2026",
    department_category: "Hukuk",
    source_department: "Hukuk",
    source_platform: "Youthall",
    alternate_sources: [],
    is_active: false,
    expired_at: "2026-11-29T00:00:00Z",
    scraped_at: "2026-12-07T11:30:00Z",
  },
];

export const SAMPLE_HEALTH: HealthResponse = {
  status: "ok",
  app_name: "Staj Radar (Önizleme)",
  active_jobs: SAMPLE_JOBS.filter((j) => j.is_active).length,
  expired_jobs: SAMPLE_JOBS.filter((j) => !j.is_active).length,
  total_jobs: SAMPLE_JOBS.length,
};

export const SAMPLE_CATEGORIES: CategoriesResponse = {
  total_active_jobs: SAMPLE_JOBS.filter((j) => j.is_active).length,
  categories: [
    { name: "Bilgisayar & Yazılım", count: 1 },
    { name: "Endüstri & Operasyon", count: 1 },
    { name: "Finans & Ekonomi & İşletme", count: 1 },
    { name: "Genel / Çok Disiplinli", count: 1 },
  ],
};

export const SAMPLE_FILTER_OPTIONS: FilterOptionsResponse = {
  platforms: [
    {
      name: "Youthall",
      count: SAMPLE_JOBS.filter(
        (j) =>
          j.is_active &&
          (j.source_platform === "Youthall" ||
            (j.alternate_sources ?? []).some((a) => a.platform === "Youthall"))
      ).length,
    },
    {
      name: "Toptalent",
      count: SAMPLE_JOBS.filter(
        (j) => j.is_active && (j.alternate_sources ?? []).some((a) => a.platform === "Toptalent")
      ).length,
    },
    {
      name: "Kariyer.net",
      count: SAMPLE_JOBS.filter(
        (j) =>
          j.is_active &&
          (j.source_platform === "Kariyer.net" ||
            (j.alternate_sources ?? []).some((a) => a.platform === "Kariyer.net"))
      ).length,
    },
  ],
  cities: CITIES,
  work_models: WORK_MODELS,
  job_types: JOB_TYPES,
  candidate_levels: CANDIDATE_LEVELS,
  sort_options: [...ACTIVE_SORT_OPTIONS],
};
