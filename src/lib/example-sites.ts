export type ExampleSector =
  | "Pemda"
  | "Kementerian"
  | "Kampus"
  | "RS"
  | "BUMN";

export const EXAMPLE_SECTORS: ReadonlyArray<ExampleSector> = [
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
    id: "pemda-jatim",
    sector: "Pemda",
    label: "jatimprov.go.id",
    caseTag: "Banyak menu",
    singleUrl: "https://jatimprov.go.id/layanan-publik",
    multiUrl: "https://jatimprov.go.id",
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
    id: "kementerian-kemdikbud",
    sector: "Kementerian",
    label: "kemdikbud.go.id",
    caseTag: "Banyak tautan",
    singleUrl: "https://www.kemdikbud.go.id/main/informasi-publik",
    multiUrl: "https://www.kemdikbud.go.id",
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
    id: "kampus-unair",
    sector: "Kampus",
    label: "unair.ac.id",
    caseTag: "Portal padat",
    singleUrl: "https://unair.ac.id/layanan/",
    multiUrl: "https://unair.ac.id",
  },
  {
    id: "rs-rscm",
    sector: "RS",
    label: "rscm.co.id",
    caseTag: "Banyak form",
    singleUrl: "https://www.rscm.co.id/index.php?XP_webview_menu=0&pageid=2",
    multiUrl: "https://www.rscm.co.id",
  },
  {
    id: "rs-fatmawati",
    sector: "RS",
    label: "rsupfatmawati.id",
    caseTag: "Layanan pasien",
    singleUrl: "https://rsupfatmawati.id/layanan",
    multiUrl: "https://rsupfatmawati.id",
  },
  {
    id: "rs-hasan-sadikin",
    sector: "RS",
    label: "rshs.or.id",
    caseTag: "Jadwal & poli",
    singleUrl: "https://web.rshs.or.id/layanan/",
    multiUrl: "https://web.rshs.or.id",
  },
  {
    id: "rs-sardjito",
    sector: "RS",
    label: "sardjito.co.id",
    caseTag: "Informasi publik",
    singleUrl: "https://sardjito.co.id/layanan/",
    multiUrl: "https://sardjito.co.id",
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
  {
    id: "bumn-bpjs",
    sector: "BUMN",
    label: "bpjs-kesehatan.go.id",
    caseTag: "Portal layanan",
    singleUrl: "https://www.bpjs-kesehatan.go.id/bpjs/pages/detail/2021/1",
    multiUrl: "https://www.bpjs-kesehatan.go.id",
  },
];
