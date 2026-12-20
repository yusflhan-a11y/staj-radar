import unittest

from src.models.job import RawJobListing
from src.pipeline.categorizer import (
    DEFAULT_CATEGORY,
    DEPARTMENT_RULES,
    categorize_job,
    categorize_job_details,
)


def _make_job(
    title: str,
    summary: str = "",
    full_description: str = "",
    source_department: str = "",
) -> RawJobListing:
    return RawJobListing(
        title=title,
        company_name="Test Şirketi",
        job_url="https://example.com/jobs/1",
        short_summary=summary or None,
        full_description=full_description or None,
        source_department=source_department or None,
        source_platform="Test",
    )


class TestCategorizer(unittest.TestCase):
    def test_rule_hygiene(self) -> None:
        """Tüm anahtar kelimeler küçük harfli, boşluksuz ve tekrarsız olmalıdır."""
        for category, (exact_words, phrases) in DEPARTMENT_RULES.items():
            for kw in exact_words + phrases:
                self.assertEqual(kw, kw.lower(), f"Büyük harf hatası ({category}): {kw}")
                self.assertEqual(kw, kw.strip(), f"Boşluk hatası ({category}): {kw}")
                self.assertTrue(bool(kw), f"Boş kelime ({category})")
            self.assertEqual(len(exact_words), len(set(exact_words)), f"Tekrar kelime ({category})")
            self.assertEqual(len(phrases), len(set(phrases)), f"Tekrar ifade ({category})")

    def test_labeled_department_accuracy(self) -> None:
        """11 bölüm ve Genel kategorisi için etiketli regresyon doğruluk testi."""
        labeled_cases = [
            # Bilgisayar & Yazılım
            (_make_job("IT Infrastructure Internship", source_department="Bilgi Teknolojileri"), "Bilgisayar & Yazılım"),
            (_make_job("Veri Bilimci ve Yazılımcı Yetiştirme Programı"), "Bilgisayar & Yazılım"),
            (_make_job("Flutter & Mobile Developer Intern"), "Bilgisayar & Yazılım"),
            (_make_job("SAP ABAP Danışmanı Stajyeri"), "Bilgisayar & Yazılım"),
            (_make_job("Summer Internship 2027: Analytics & Insights"), "Bilgisayar & Yazılım"),
            (_make_job("Commencis Cloud Camp 2027"), "Bilgisayar & Yazılım"),
            # Elektrik & Elektronik
            (_make_job("Gömülü Sistem ve STM32 Stajyeri"), "Elektrik & Elektronik"),
            (_make_job("PLC Otomasyon Mühendisi"), "Elektrik & Elektronik"),
            # Makine & Havacılık & Üretim
            (_make_job("Production Intern"), "Makine & Havacılık & Üretim"),
            (_make_job("Summer Internship 2027: Manufacturing | Gebze Plant"), "Makine & Havacılık & Üretim"),
            (_make_job("HVAC ve Mekanik Tasarım Stajyeri"), "Makine & Havacılık & Üretim"),
            (_make_job("Catia / SolidWorks Üretim Stajyeri"), "Makine & Havacılık & Üretim"),
            # Endüstri & Operasyon
            (_make_job("New Graduates 2027: Purchases Manager"), "Endüstri & Operasyon"),
            (_make_job("Summer Internship 2027: Supply Chain"), "Endüstri & Operasyon"),
            (_make_job("Proje Yönetici Yardımcısı"), "Endüstri & Operasyon"),
            (_make_job("Agile Scrum Master / Product Owner Intern"), "Endüstri & Operasyon"),
            # İnşaat & Mimarlık & Çevre
            (_make_job("Şantiye ve İnşaat Mühendisliği Stajyeri"), "İnşaat & Mimarlık & Çevre"),
            (_make_job("BIM / Revit Mimarlık Stajyeri"), "İnşaat & Mimarlık & Çevre"),
            (_make_job("ESG ve Sürdürülebilirlik Stajyeri"), "İnşaat & Mimarlık & Çevre"),
            # Kimya & Gıda & Sağlık & İlaç
            (_make_job("Sahaya İlk Adım Stajyer Laborant"), "Kimya & Gıda & Sağlık & İlaç"),
            (_make_job("Klinik Araştırma & Farmakovijilans Stajyeri"), "Kimya & Gıda & Sağlık & İlaç"),
            (_make_job("Gıda Mühendisliği HACCP Stajyeri"), "Kimya & Gıda & Sağlık & İlaç"),
            # Pazarlama & Satış
            (_make_job("Sales - Marketing Intern"), "Pazarlama & Satış"),
            (_make_job("Otogaz Satış Yöneticisi (Marmara Bölge)"), "Pazarlama & Satış"),
            (_make_job("Long-Term Intern – Corporate Communications"), "Pazarlama & Satış"),
            (_make_job("SEO & Performans Pazarlama Stajyeri"), "Pazarlama & Satış"),
            # Finans & Ekonomi & İşletme
            (_make_job("Burgan Finansal Kiralama Muhasebe Stajyeri"), "Finans & Ekonomi & İşletme"),
            (_make_job("Bağımsız Denetim ve Vergi Stajyeri"), "Finans & Ekonomi & İşletme"),
            (_make_job("Management Consulting Intern"), "Finans & Ekonomi & İşletme"),
            # İnsan Kaynakları
            (_make_job("Uzun Dönem İnsan Kaynakları Stajyeri"), "İnsan Kaynakları"),
            (_make_job("People & Culture Intern"), "İnsan Kaynakları"),
            (_make_job("Jet Talent", summary="TEI Yetenek Kazanımı ve İşveren Markası vaka çalışması"), "İnsan Kaynakları"),
            # Hukuk
            (_make_job("Stajyer Avukat"), "Hukuk"),
            (_make_job("KVKK ve Uyum Stajyeri"), "Hukuk"),
            # Tasarım & Medya
            (_make_job("Video & AI Content Creator Intern"), "Tasarım & Medya"),
            (_make_job("Figma UI/UX Product Designer Intern"), "Tasarım & Medya"),
        ]

        for job, expected in labeled_cases:
            with self.subTest(title=job.title):
                self.assertEqual(categorize_job(job), expected)

    def test_false_positive_traps(self) -> None:
        """Türkçe/İngilizce tuzak ifadeler yanlış bölüm atamamalı."""
        traps = [
            _make_job("Gel Bi' Keşfet", summary="Eczacıbaşı webinar serisi ile kariyerini keşfet."),
            _make_job("Kahramanmaraş Hibrit Genç Yetenek Programı", summary="Genel katılıma açık hibrit kariyer programı."),
            _make_job(
                "DigiConnect Online Gelişim Programı",
                summary="24 üretim tesisimiz ve 4 Ar-Ge ve Tasarım Merkezimiz ile gençlerle buluşuyoruz.",
            ),
            _make_job(
                "Campus Ambassador Program",
                summary="If you want to make it happen, apply for it now and join our community.",
            ),
        ]
        for job in traps:
            with self.subTest(title=job.title):
                self.assertEqual(categorize_job(job), DEFAULT_CATEGORY)

    def test_multi_department_background_tags(self) -> None:
        """Çok departmanlı ilanlar önde Genel görünürken arkada tüm uygun bölümleri taşımalı."""
        aselsan = _make_job(
            title="a Yetenek 3",
            source_department="Çeşitli Departmanlar",
            full_description=(
                "Elektrik Mühendisliği, Elektronik Mühendisliği, Kontrol ve Otomasyon, "
                "Bilgisayar Mühendisliği, Yapay Zeka Mühendisliği, Makine Mühendisliği ve "
                "Havacılık Mühendisliği 3. sınıf öğrencileri başvurabilir."
            ),
        )
        primary, eligible = categorize_job_details(aselsan)
        self.assertEqual(primary, DEFAULT_CATEGORY)
        self.assertIn("Bilgisayar & Yazılım", eligible)
        self.assertIn("Elektrik & Elektronik", eligible)
        self.assertIn("Makine & Havacılık & Üretim", eligible)

        siemens = _make_job(
            title="Part-Time Working Student",
            source_department="Satış, Elektrik / Elektronik, Bilgi Teknolojileri, Finans, İnsan Kaynakları",
        )
        primary_s, eligible_s = categorize_job_details(siemens)
        self.assertEqual(primary_s, DEFAULT_CATEGORY)
        for expected_dept in (
            "Pazarlama & Satış",
            "Elektrik & Elektronik",
            "Bilgisayar & Yazılım",
            "Finans & Ekonomi & İşletme",
            "İnsan Kaynakları",
        ):
            self.assertIn(expected_dept, eligible_s)

    def test_focused_roles_do_not_leak_unrelated_departments(self) -> None:
        """Odaklı tek-rol ilanları yan kelimeler yüzünden Bilgisayar & Yazılım filtresine sızmamalı."""
        non_cs_jobs = [
            _make_job(
                "New Graduates 2027: Purchases Manager",
                summary="Passion for analytics and strategic procurement.",
                full_description="Procurement analytics, supply chain, and supplier strategy.",
            ),
            _make_job(
                "Business Development (Intern)",
                source_department="İş Geliştirme",
                summary="Retail intelligence and ERP workflows for sales teams.",
                full_description="ERP workflows, SQL insights, sales tracking, and customer growth.",
            ),
            _make_job(
                "Long-Term Intern – Risk and Internal Audit",
                source_department="Denetim",
                full_description="Internal audit, financial risk, SAP reporting, and IT controls.",
            ),
            _make_job(
                "Future Commencer Summer Internship Program / Design",
                full_description="End to end UI/UX design processes alongside software and cloud teams.",
            ),
            _make_job(
                "Video & AI Content Creator Intern",
                full_description="Short-form video production, Reels, TikTok, AI-powered visual design.",
            ),
        ]
        for job in non_cs_jobs:
            with self.subTest(title=job.title):
                _, eligible = categorize_job_details(job)
                self.assertNotIn("Bilgisayar & Yazılım", eligible)

        # Gerçek hibrit ve gerçek IT/Yazılım ilanları hâlâ eşleşmeli
        real_cs = _make_job("IT Infrastructure Internship", source_department="Bilgi Teknolojileri")
        self.assertIn("Bilgisayar & Yazılım", categorize_job_details(real_cs)[1])

        hybrid_cs = _make_job(
            "Software & Frontend Developer / UI/UX Intern",
            full_description="Build React, TypeScript web interfaces and Figma design systems.",
        )
        hybrid_primary, hybrid_eligible = categorize_job_details(hybrid_cs)
        self.assertEqual(hybrid_primary, "Bilgisayar & Yazılım")
        self.assertIn("Bilgisayar & Yazılım", hybrid_eligible)
        self.assertIn("Tasarım & Medya", hybrid_eligible)

    def test_real_world_audit_precision_cases(self) -> None:
        """Canlı veritabanı denetiminde yakalanan gerçek hataların regresyon testleri."""
        cases = [
            (
                _make_job(
                    "AŞÇILIK BÖLÜMÜ STAJYERİ",
                    full_description="Fabrikamızın mutfak bölümünde görevlendirilmek üzere Meslek Lisesi Aşçılık Bölümü son sınıf stajyer öğrencisi arıyoruz.",
                ),
                "Gastronomi & Turizm",
            ),
            (
                _make_job(
                    "Stajyer",
                    summary="**STAJYER (ÇİKOLATA VE ÜRETİM BÖLÜMÜ)** Tatlı dünyasının en özel markalarından La Vie Praline.",
                    full_description="Yiyecek ve içecek sektöründe faaliyet gösteren firmamızın çikolata ve üretim bölümünde stajyer arıyoruz.",
                ),
                "Gastronomi & Turizm",
            ),
            (
                _make_job(
                    "Stajyer",
                    source_department="Uzman Yardımcısı, Turizm",
                    summary="Otelimizin Yiyecek & İçecek, Mutfak, İnsan Kaynakları ve Muhasebe departmanlarında görev alacak stajyerler.",
                ),
                "Gastronomi & Turizm",
            ),
            (
                _make_job(
                    "Turizm Operasyon Stajyeri",
                    source_department="Operasyon",
                    summary="Turizm sektöründe operasyon ve rezervasyon süreçlerinde görev alacak stajyer.",
                ),
                "Gastronomi & Turizm",
            ),
            (
                _make_job(
                    "Stajyer Etüt Öğretmeni",
                    source_department="Eğitim",
                    full_description="Üniversitelerin eğitim fakültelerinden mezun veya son sınıf öğretmen adayları.",
                ),
                "Eğitim & Öğretmenlik",
            ),
            (
                _make_job(
                    "Stajyer Eğitmen",
                    source_department="Uzman Yardımcısı, Eğitim",
                    summary="Elizinn Gıda ve Tekstil mağazalarında görev alacak stajyer eğitmen.",
                ),
                "Eğitim & Öğretmenlik",
            ),
            (
                _make_job("Career Experıence Drıve Intern – Marketıng"),
                "Pazarlama & Satış",
            ),
            (
                _make_job("Media Wıntern, Consumer Products", source_department="Program"),
                "Tasarım & Medya",
            ),
            (
                _make_job(
                    "Sourcing Intern",
                    source_department="Üretim / İmalat",
                    full_description="Tekstil koleksiyonları için tedarik ve üretim süreçlerine destek.",
                ),
                "Endüstri & Operasyon",
            ),
            (
                _make_job(
                    "Yarı Zamanlı Ürün Geliştirme ve Test Asistanı",
                    full_description="Yeni nesil insan kaynakları teknolojileri geliştiren şirketimizde işletmelerin İK ve işe alım süreçlerini dijitalleştiren bulut tabanlı SaaS ürünlerimiz (HRinONE ve HireinONE) için ürün geliştirme ve test asistanı arıyoruz.",
                ),
                "Bilgisayar & Yazılım",
            ),
            (
                _make_job(
                    "Stajyer",
                    source_department="İnsan Kaynakları",
                    full_description="Prefabrik Sanayi Yapıları, Köprü Kirişleri, Altyapı Ürünleri ve Çevre Düzenleme Elemanları üretimi yapan fabrikamız için stajyer arıyoruz.",
                ),
                "İnsan Kaynakları",
            ),
            (
                _make_job(
                    "Stajyer (Genel)",
                    source_department="Uzman, İdari İşler",
                    full_description="Lokman Hekim Sağlık Grubu bünyesinde idari birimlerimizde görevlendirilmek üzere stajyer öğrenci aranmaktadır.",
                ),
                "Finans & Ekonomi & İşletme",
            ),
        ]
        for job, expected in cases:
            with self.subTest(title=job.title, src=job.source_department):
                self.assertEqual(categorize_job(job), expected)


if __name__ == "__main__":
    unittest.main()
