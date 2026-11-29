import { Moon, Sun } from "lucide-react";
import { useTheme } from "../../context/ThemeContext";

export function ThemeToggle() {
  const { theme, toggleTheme } = useTheme();

  return (
    <button
      type="button"
      onClick={toggleTheme}
      aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
      title={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
      className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-charcoal-700/30 bg-charcoal-900/10 text-charcoal-800 transition-colors hover:bg-charcoal-800/20 dark:border-charcoal-700 dark:bg-charcoal-900 dark:text-warm-100 dark:hover:bg-charcoal-800"
    >
      {theme === "dark" ? (
        <Sun className="h-4 w-4 text-gold-400 transition-transform hover:rotate-45" />
      ) : (
        <Moon className="h-4 w-4 text-forest-800 transition-transform hover:-rotate-12" />
      )}
    </button>
  );
}
