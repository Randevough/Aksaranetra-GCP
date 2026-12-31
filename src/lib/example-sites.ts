export type ExampleSector =
  | "Demo"
  | "Pemda"
  | "Kementerian"
  | "Kampus"
  | "RS"
  | "BUMN";

export const EXAMPLE_SECTORS: ReadonlyArray<ExampleSector> = [
  "Demo",
  "Pemda",
  "Kementerian",
  "Kampus",
  "RS",
  "BUMN",
];

export interface ExampleSite {
  id: string;
  sector: ExampleSector;
  label: string;
  caseTag: string;
  singleUrl: string;
  multiUrl: string;
}

export const CURATED_EXAMPLE_SITES: ReadonlyArray<ExampleSite> = [
  {
    id: "demo-nhs",
    sector: "Demo",
    label: "nhs.uk",
    caseTag: "Kesehatan · Teruji",
    singleUrl: "https://www.nhs.uk/",
    multiUrl: "https://www.nhs.uk/",
  },
  {
    id: "demo-w3c-before",
    sector: "Demo",
    label: "w3.org/WAI (before)",
    caseTag: "Banyak temuan · Teruji",
    singleUrl: "https://www.w3.org/WAI/demos/bad/before/home.html",
    multiUrl: "https://www.w3.org/WAI/demos/bad/before/home.html",
  },
  {
    id: "demo-example",
    sector: "Demo",
    label: "example.com",
    caseTag: "Uji cepat · Teruji",
    singleUrl: "https://example.com",
    multiUrl: "https://example.com",
  },
  {
    id: "pemda-peraturan",
    sector: "Pemda",
    label: "peraturan.go.id",
    caseTag: "Regulasi (75 KB)",
    singleUrl: "https://peraturan.go.id/",
    multiUrl: "https://peraturan.go.id/",
  },
  {
    id: "pemda-sulsel",
    sector: "Pemda",
    label: "sulselprov.go.id",
    caseTag: "Portal daerah (29 KB)",
    singleUrl: "https://sulselprov.go.id/berita",
    multiUrl: "https://sulselprov.go.id",
  },
  {
    id: "pemda-data",
    sector: "Pemda",
    label: "data.go.id",
    caseTag: "Satu Data Indonesia",
    singleUrl: "https://data.go.id/",
    multiUrl: "https://data.go.id/",
  },
  {
    id: "kementerian-kemenkeu",
    sector: "Kementerian",
    label: "kemenkeu.go.id",
    caseTag: "Informasi publik (23 KB)",
    singleUrl: "https://www.kemenkeu.go.id/informasi-publik",
    multiUrl: "https://www.kemenkeu.go.id",
  },
  {
    id: "kementerian-kemkes",
    sector: "Kementerian",
    label: "kemkes.go.id",
    caseTag: "Layanan kesehatan (36 KB)",
    singleUrl: "https://www.kemkes.go.id/id/layanan",
    multiUrl: "https://www.kemkes.go.id",
  },
  {
    id: "kementerian-govuk",
    sector: "Kementerian",
    label: "gov.uk",
    caseTag: "Portal pemerintah (86 KB)",
    singleUrl: "https://www.gov.uk/",
    multiUrl: "https://www.gov.uk/",
  },
  {
    id: "kampus-itb",
    sector: "Kampus",
    label: "itb.ac.id",
    caseTag: "Pendidikan (99 KB)",
    singleUrl: "https://www.itb.ac.id/pendidikan",
    multiUrl: "https://www.itb.ac.id",
  },
  {
    id: "kampus-upnvj",
    sector: "Kampus",
    label: "upnvj.ac.id",
    caseTag: "Portal kampus (137 KB)",
    singleUrl: "https://www.upnvj.ac.id/",
    multiUrl: "https://www.upnvj.ac.id/",
  },
  {
    id: "kampus-undip",
    sector: "Kampus",
    label: "undip.ac.id",
    caseTag: "Portal kampus (173 KB)",
    singleUrl: "https://www.undip.ac.id/",
    multiUrl: "https://www.undip.ac.id/",
  },
  {
    id: "rs-soetomo",
    sector: "RS",
    label: "rsudrsoetomo.jatimprov.go.id",
    caseTag: "Profil & layanan (74 KB)",
    singleUrl: "https://rsudrsoetomo.jatimprov.go.id/profil/tentang-kami",
    multiUrl: "https://rsudrsoetomo.jatimprov.go.id",
  },
  {
    id: "rs-tarakan",
    sector: "RS",
    label: "rsudtarakan.jakarta.go.id",
    caseTag: "Jadwal dokter",
    singleUrl: "https://rsudtarakan.jakarta.go.id/jadwaldokter",
    multiUrl: "https://rsudtarakan.jakarta.go.id",
  },
  {
    id: "rs-ugm",
    sector: "RS",
    label: "rsa.ugm.ac.id",
    caseTag: "Poliklinik & MCU",
    singleUrl: "https://rsa.ugm.ac.id/layanan-poliklinik-medical-check-up/",
    multiUrl: "https://rsa.ugm.ac.id",
  },
  {
    id: "bumn-w3c-wai",
    sector: "BUMN",
    label: "w3.org/WAI",
    caseTag: "Standar web (41 KB)",
    singleUrl: "https://www.w3.org/WAI/",
    multiUrl: "https://www.w3.org/WAI/",
  },
  {
    id: "bumn-usagov",
    sector: "BUMN",
    label: "usa.gov",
    caseTag: "Layanan publik (46 KB)",
    singleUrl: "https://www.usa.gov/",
    multiUrl: "https://www.usa.gov/",
  },
  {
    id: "bumn-pos",
    sector: "BUMN",
    label: "posindonesia.co.id",
    caseTag: "Lacak & tarif (78 KB)",
    singleUrl: "https://www.posindonesia.co.id/id/tracking",
    multiUrl: "https://www.posindonesia.co.id",
  },
];
