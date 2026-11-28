import { Globe } from "lucide-react";
import { useTranslation } from "react-i18next";

const LANGUAGES = [
  { code: "en", label: "EN" },
  { code: "hi", label: "हिन्दी" },
  { code: "kn", label: "ಕನ್ನಡ" },
];

export function LanguageSelector() {
  const { i18n } = useTranslation();

  const handleChange = (code: string) => {
    i18n.changeLanguage(code);
    localStorage.setItem("sm_lang", code);
  };

  return (
    <div className="inline-flex items-center gap-1 rounded-full border border-[#E5E7EB] bg-[#F7F7F5] px-2 py-1 text-xs">
      <Globe className="h-3.5 w-3.5 text-[#6D5EF8]" />
      {LANGUAGES.map((l) => (
        <button
          key={l.code}
          type="button"
          onClick={() => handleChange(l.code)}
          className={`rounded-full px-2 py-0.5 font-medium transition ${
            i18n.language === l.code
              ? "bg-[#6D5EF8] text-white"
              : "text-[#6B7280] hover:text-[#171717]"
          }`}
        >
          {l.label}
        </button>
      ))}
    </div>
  );
}
