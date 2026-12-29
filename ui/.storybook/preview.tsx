import type { Preview } from "@storybook/react-vite";
import { MemoryRouter } from "react-router-dom";
import { ToastProvider } from "../src/components/chrome/Toast";
import { api } from "../src/api/client";
import { FontUrlContext } from "../src/lib/useFontFace";
import "../src/styles/index.css";

const preview: Preview = {
  parameters: { layout: "fullscreen", controls: { disable: true } },
  decorators: [
    (Story) => (
      <MemoryRouter>
        <ToastProvider>
          <FontUrlContext.Provider value={api.fontUrl}>
            <div style={{ height: "100vh", width: "100vw" }}>
              <Story />
            </div>
          </FontUrlContext.Provider>
        </ToastProvider>
      </MemoryRouter>
    ),
  ],
};
export default preview;
