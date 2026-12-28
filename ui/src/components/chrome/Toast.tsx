import { createContext, useCallback, useContext, useRef, useState, type ReactNode } from "react";

type Show = (message: string) => void;
const ToastContext = createContext<Show>(() => {});
export const useToast = () => useContext(ToastContext);

/** DESIGN 4.2: dark pill, bottom centre, no leading dot, role=status, auto-dismiss 2.3 s. */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [msg, setMsg] = useState<string | null>(null);
  const [visible, setVisible] = useState(false);
  const timer = useRef<number>(0);
  const show = useCallback((m: string) => {
    window.clearTimeout(timer.current);
    setMsg(m);
    setVisible(true);
    timer.current = window.setTimeout(() => setVisible(false), 2300);
  }, []);
  return (
    <ToastContext.Provider value={show}>
      {children}
      <div
        role="status"
        aria-live="polite"
        className={`fixed bottom-5 left-1/2 z-50 whitespace-nowrap rounded-[6px] border border-[#262C36] bg-ink px-4 py-2 text-[12.5px] font-medium text-white shadow-lg transition-all duration-150 ${
          visible ? "-translate-x-1/2 opacity-100" : "pointer-events-none -translate-x-1/2 translate-y-[10px] opacity-0"
        }`}
      >
        {msg}
      </div>
    </ToastContext.Provider>
  );
}
