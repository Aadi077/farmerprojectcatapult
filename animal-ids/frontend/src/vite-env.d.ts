/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_GOOGLE_MAPS_API_KEY?: string;
  readonly VITE_API_URL?: string;
  readonly VITE_DEV_API_PORT?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
