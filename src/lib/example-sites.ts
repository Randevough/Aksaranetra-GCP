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
    id: "demo-w3c-before",
    sector: "Demo",
    label: "w3.org/WAI (before)",
    caseTag: "Banyak temuan WCAG",
    singleUrl: "https://www.w3.org/WAI/demos/bad/before/home.html",
    multiUrl: "https://www.w3.org/WAI/demos/bad/before/home.html",
  },
  {
    id: "demo-w3c-after",
    sector: "Demo",
    label: "w3.org/WAI (after)",
    caseTag: "Pembanding aksesibel",
    singleUrl: "https://www.w3.org/WAI/demos/bad/after/home.html",
    multiUrl: "https://www.w3.org/WAI/demos/bad/after/home.html",
  },
  {
    id: "demo-example",
    sector: "Demo",
    label: "example.com",
    caseTag: "Uji cepat",
    singleUrl: "https://example.com",
    multiUrl: "https://example.com",
  },
  {
    id: "pemda-sulsel",
    sector: "Pemda",
    label: "sulselprov.go.id",
    caseTag: "Portal daerah",
    singleUrl: "https://sulselprov.go.id/berita",
    multiUrl: "https://sulselprov.go.id",
  },
  {
    id: "pemda-kepri",
    sector: "Pemda",
    label: "kepriprov.go.id",
    caseTag: "Layanan publik",
    singleUrl: "https://kepriprov.go.id/berita",
    multiUrl: "https://kepriprov.go.id",
  },
  {
    id: "pemda-jakarta",
    sector: "Pemda",
    label: "jakarta.go.id",
    caseTag: "Portal padat",
    singleUrl: "https://www.jakarta.go.id/layanan",
    multiUrl: "https://www.jakarta.go.id",
  },
  {
    id: "kementerian-komdigi",
    sector: "Kementerian",
    label: "komdigi.go.id",
    caseTag: "Portal regulasi",
    singleUrl: "https://www.komdigi.go.id/berita",
    multiUrl: "https://www.komdigi.go.id",
  },
  {
    id: "kementerian-kemkes",
    sector: "Kementerian",
    label: "kemkes.go.id",
    caseTag: "Layanan publik",
    singleUrl: "https://www.kemkes.go.id/id/layanan",
    multiUrl: "https://www.kemkes.go.id",
  },
  {
    id: "kementerian-kemenkeu",
    sector: "Kementerian",
    label: "kemenkeu.go.id",
    caseTag: "Portal padat",
    singleUrl: "https://www.kemenkeu.go.id/informasi-publik",
    multiUrl: "https://www.kemenkeu.go.id",
  },
  {
    id: "kampus-ui",
    sector: "Kampus",
    label: "ui.ac.id",
    caseTag: "Portal akademik",
    singleUrl: "https://www.ui.ac.id/pendidikan/",
    multiUrl: "https://www.ui.ac.id",
  },
  {
    id: "kampus-ugm",
    sector: "Kampus",
    label: "ugm.ac.id",
    caseTag: "Berita & riset",
    singleUrl: "https://ugm.ac.id/id/akademik/",
    multiUrl: "https://ugm.ac.id",
  },
  {
    id: "kampus-itb",
    sector: "Kampus",
    label: "itb.ac.id",
    caseTag: "Banyak menu",
    singleUrl: "https://www.itb.ac.id/pendidikan",
    multiUrl: "https://www.itb.ac.id",
  },
  {
    id: "rs-soetomo",
    sector: "RS",
    label: "rsudrsoetomo.jatimprov.go.id",
    caseTag: "Profil & layanan RS",
    singleUrl: "https://rsudrsoetomo.jatimprov.go.id/profil/tentang-kami",
    multiUrl: "https://rsudrsoetomo.jatimprov.go.id",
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
    id: "rs-tarakan",
    sector: "RS",
    label: "rsudtarakan.jakarta.go.id",
    caseTag: "Jadwal dokter",
    singleUrl: "https://rsudtarakan.jakarta.go.id/jadwaldokter",
    multiUrl: "https://rsudtarakan.jakarta.go.id",
  },
  {
    id: "bumn-pln",
    sector: "BUMN",
    label: "pln.co.id",
    caseTag: "Layanan pelanggan",
    singleUrl: "https://web.pln.co.id/pelanggan/layanan-online",
    multiUrl: "https://web.pln.co.id",
  },
  {
    id: "bumn-kai",
    sector: "BUMN",
    label: "kai.id",
    caseTag: "Banyak form",
    singleUrl: "https://www.kai.id/information/passenger_services",
    multiUrl: "https://www.kai.id",
  },
  {
    id: "bumn-pos",
    sector: "BUMN",
    label: "posindonesia.co.id",
    caseTag: "Lacak & tarif",
    singleUrl: "https://www.posindonesia.co.id/id/tracking",
    multiUrl: "https://www.posindonesia.co.id",
  },
];
