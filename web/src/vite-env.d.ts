/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Base URL of Roger's API, e.g. "http://localhost:8000/api". Unset means the mock. */
  readonly VITE_API_BASE_URL?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
