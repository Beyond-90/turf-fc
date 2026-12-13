import { useEffect, useState } from "react";
import { from24, to24 } from "../domain/time";

/** Number input that lets you type freely (e.g. "1.") and only reports valid numbers. */
export function Num({ value, onChange, min, max, step = 1, disabled, label, id }: { value: number; onChange: (n: number) => void; min?: number; max?: number; step?: number; disabled?: boolean; label?: string; id?: string }) {
  const [txt, setTxt] = useState(String(value));
  useEffect(() => { if (Number(txt) !== value) setTxt(String(value)); /* eslint-disable-next-line */ }, [value]);
  return <input id={id} aria-label={label} type="number" inputMode="decimal" step={step} min={min} max={max} disabled={disabled} value={txt}
    onChange={(e) => { setTxt(e.target.value); const n = Number(e.target.value); if (e.target.value !== "" && !Number.isNaN(n)) onChange(n); }} />;
}

/** 12-hour time picker: hour, minute and AM/PM dropdowns, so nothing is typed and nothing can be mis-formatted. */
export function TimePicker({ value, onChange, label }: { value: string; onChange: (hhmm: string) => void; label: string }) {
  const { hour, minute, pm } = from24(value);
  const mins = [...new Set([...Array.from({ length: 12 }, (_, i) => i * 5), minute])].sort((a, b) => a - b);
  return <div className="field"><label>{label}</label>
    <div className="three">
      <select aria-label={`${label} hour`} value={hour} onChange={(e) => onChange(to24(Number(e.target.value), minute, pm))}>{Array.from({ length: 12 }, (_, i) => i + 1).map((h) => <option key={h}>{h}</option>)}</select>
      <select aria-label={`${label} minute`} value={minute} onChange={(e) => onChange(to24(hour, Number(e.target.value), pm))}>{mins.map((m) => <option key={m} value={m}>{String(m).padStart(2, "0")}</option>)}</select>
      <select aria-label={`${label} AM or PM`} value={pm ? "PM" : "AM"} onChange={(e) => onChange(to24(hour, minute, e.target.value === "PM"))}><option>AM</option><option>PM</option></select>
    </div></div>;
}
