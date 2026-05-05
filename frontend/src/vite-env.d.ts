/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Full origin of the FastAPI service in production, e.g. https://fmap-api.onrender.com */
  readonly VITE_API_URL?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
