export type Point = [string, number];

export type SeriesKey = "overwerder" | "over" | "astro" | "zollenspieker" | "st_pauli";

export interface SurgeLine {
  rank: number;
  label: string;
  cm: number;
}

export interface SturmflutLine {
  stufe: string;
  cm: number;
}

export interface Payload {
  generated_at: string;
  now: string;
  forecast_start: string;
  units: string;
  gauge_zero_m_nhn: number | null;
  hours_back: number;
  reference_lines: Record<string, number>;
  gelaende_cm?: number | null;
  surge_lines?: SurgeLine[];
  sturmflut_lines?: SturmflutLine[];
  surge_doc_url?: string;
  recent_doc_url?: string;
  eda_doc_url?: string;
  series: Partial<Record<SeriesKey, Point[]>>;
}
