import { execFileSync } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { defineConfig, type Connect, type Plugin } from 'vite';
import react from '@vitejs/plugin-react';

const FRONTEND_ROOT = fileURLToPath(new URL('.', import.meta.url));
const PROJECT_ROOT = path.resolve(FRONTEND_ROOT, '..');
const MASTER_DATA_API_SCRIPT = path.resolve(FRONTEND_ROOT, 'tools', 'master_data_api.py');
const POINTS_API_SCRIPT = path.resolve(FRONTEND_ROOT, 'tools', 'points_api.py');
const INDICATOR_API_SCRIPT = path.resolve(FRONTEND_ROOT, 'tools', 'indicator_api.py');
const QUALITY_API_SCRIPT = path.resolve(FRONTEND_ROOT, 'tools', 'quality_api.py');
const RUNTIME_API_ORIGIN = process.env.MASTER_DATA_API_ORIGIN?.trim();

function runPythonApi(apiScript: string, action: string, payload: Record<string, string> = {}) {
  const pythonBinary = process.platform === 'win32' ? 'python' : 'python3';
  const fallbackBinary = pythonBinary === 'python3' ? 'python' : 'python3';

  for (const binary of [pythonBinary, fallbackBinary]) {
    try {
      const stdout = execFileSync(binary, [apiScript, action, JSON.stringify(payload)], {
        cwd: PROJECT_ROOT,
        encoding: 'utf-8',
        env: { ...process.env, PYTHONIOENCODING: 'utf-8', PYTHONUTF8: '1' },
      });

      return JSON.parse(stdout);
    } catch (error) {
      if (binary === fallbackBinary) {
        throw error;
      }
    }
  }

  throw new Error('No Python runtime available for Vite API middleware.');
}

function writeJsonResponse(res: Connect.ServerResponse, statusCode: number, payload: unknown) {
  res.statusCode = statusCode;
  res.setHeader('Content-Type', 'application/json; charset=utf-8');
  res.end(JSON.stringify(payload));
}

function createMasterDataApiMiddleware(): Connect.NextHandleFunction {
  return (req, res, next) => {
    if (!req.url) {
      next();
      return;
    }

    const requestUrl = new URL(req.url, 'http://127.0.0.1');

    if (requestUrl.pathname === '/api/master-data/overview') {
      try {
        writeJsonResponse(res, 200, runPythonApi(MASTER_DATA_API_SCRIPT, 'overview'));
      } catch (error) {
        writeJsonResponse(res, 500, {
          message: 'Failed to read master data overview from DuckDB.',
          detail: error instanceof Error ? error.message : String(error),
        });
      }
      return;
    }

    if (requestUrl.pathname === '/api/master-data/entity') {
      const key = requestUrl.searchParams.get('key');
      if (!key) {
        writeJsonResponse(res, 400, { message: 'Missing entity key.' });
        return;
      }

      try {
        writeJsonResponse(res, 200, runPythonApi(MASTER_DATA_API_SCRIPT, 'entity', { key }));
      } catch (error) {
        writeJsonResponse(res, 500, {
          message: `Failed to read entity "${key}" from DuckDB.`,
          detail: error instanceof Error ? error.message : String(error),
        });
      }
      return;
    }

    if (requestUrl.pathname === '/api/points/overview') {
      try {
        writeJsonResponse(res, 200, runPythonApi(POINTS_API_SCRIPT, 'overview'));
      } catch (error) {
        writeJsonResponse(res, 500, {
          message: 'Failed to read points overview from DuckDB.',
          detail: error instanceof Error ? error.message : String(error),
        });
      }
      return;
    }

    if (requestUrl.pathname === '/api/points/detail') {
      const pointId = requestUrl.searchParams.get('pointId');
      if (!pointId) {
        writeJsonResponse(res, 400, { message: 'Missing pointId.' });
        return;
      }

      try {
        writeJsonResponse(res, 200, runPythonApi(POINTS_API_SCRIPT, 'detail', { pointId }));
      } catch (error) {
        writeJsonResponse(res, 500, {
          message: `Failed to read point "${pointId}" from DuckDB.`,
          detail: error instanceof Error ? error.message : String(error),
        });
      }
      return;
    }

    if (requestUrl.pathname === '/api/indicators/overview') {
      try {
        const payload = runPythonApi(INDICATOR_API_SCRIPT, 'overview');
        if ('__error__' in payload) {
          writeJsonResponse(res, payload.__error__.statusCode ?? 500, payload.__error__);
          return;
        }
        writeJsonResponse(res, 200, payload);
      } catch (error) {
        writeJsonResponse(res, 500, {
          message: 'Failed to read indicators overview from DuckDB.',
          detail: error instanceof Error ? error.message : String(error),
        });
      }
      return;
    }

    if (requestUrl.pathname === '/api/indicators/detail') {
      const indicatorCode = requestUrl.searchParams.get('indicatorCode');
      if (!indicatorCode) {
        writeJsonResponse(res, 400, { message: 'Missing indicatorCode.' });
        return;
      }

      try {
        const payload = runPythonApi(INDICATOR_API_SCRIPT, 'detail', { indicatorCode });
        if ('__error__' in payload) {
          writeJsonResponse(res, payload.__error__.statusCode ?? 500, payload.__error__);
          return;
        }
        writeJsonResponse(res, 200, payload);
      } catch (error) {
        writeJsonResponse(res, 500, {
          message: `Failed to read indicator "${indicatorCode}" from DuckDB.`,
          detail: error instanceof Error ? error.message : String(error),
        });
      }
      return;
    }

    if (requestUrl.pathname === '/api/indicators/execution-detail') {
      const indicatorCode = requestUrl.searchParams.get('indicatorCode');
      const batchId = requestUrl.searchParams.get('batchId');
      if (!indicatorCode) {
        writeJsonResponse(res, 400, { message: 'Missing indicatorCode.' });
        return;
      }
      if (!batchId) {
        writeJsonResponse(res, 400, { message: 'Missing batchId.' });
        return;
      }

      try {
        const payload = runPythonApi(INDICATOR_API_SCRIPT, 'execution-detail', { indicatorCode, batchId });
        if ('__error__' in payload) {
          writeJsonResponse(res, payload.__error__.statusCode ?? 500, payload.__error__);
          return;
        }
        writeJsonResponse(res, 200, payload);
      } catch (error) {
        writeJsonResponse(res, 500, {
          message: `Failed to read execution detail for "${batchId}".`,
          detail: error instanceof Error ? error.message : String(error),
        });
      }
      return;
    }

    if (requestUrl.pathname === '/api/indicators/demo-run') {
      if (req.method !== 'POST') {
        writeJsonResponse(res, 405, { message: 'Method not allowed.' });
        return;
      }

      const indicatorCode = requestUrl.searchParams.get('indicatorCode');
      if (!indicatorCode) {
        writeJsonResponse(res, 400, { message: 'Missing indicatorCode.' });
        return;
      }

      try {
        const payload = runPythonApi(INDICATOR_API_SCRIPT, 'demo-run', { indicatorCode });
        if ('__error__' in payload) {
          writeJsonResponse(res, payload.__error__.statusCode ?? 500, payload.__error__);
          return;
        }
        writeJsonResponse(res, 200, payload);
      } catch (error) {
        writeJsonResponse(res, 500, {
          message: `Failed to run indicator demo for "${indicatorCode}".`,
          detail: error instanceof Error ? error.message : String(error),
        });
      }
      return;
    }

    if (requestUrl.pathname === '/api/quality/overview') {
      try {
        writeJsonResponse(res, 200, runPythonApi(QUALITY_API_SCRIPT, 'overview'));
      } catch (error) {
        writeJsonResponse(res, 500, {
          message: 'Failed to read quality overview from DuckDB.',
          detail: error instanceof Error ? error.message : String(error),
        });
      }
      return;
    }

    if (requestUrl.pathname === '/api/quality/task-detail') {
      const taskName = requestUrl.searchParams.get('taskName');
      if (!taskName) {
        writeJsonResponse(res, 400, { message: 'Missing taskName.' });
        return;
      }

      try {
        writeJsonResponse(res, 200, runPythonApi(QUALITY_API_SCRIPT, 'task-detail', { taskName }));
      } catch (error) {
        writeJsonResponse(res, 500, {
          message: `Failed to read quality task "${taskName}" from DuckDB.`,
          detail: error instanceof Error ? error.message : String(error),
        });
      }
      return;
    }

    if (requestUrl.pathname === '/api/quality/batch-detail') {
      const batchId = requestUrl.searchParams.get('batchId');
      if (!batchId) {
        writeJsonResponse(res, 400, { message: 'Missing batchId.' });
        return;
      }

      try {
        writeJsonResponse(res, 200, runPythonApi(QUALITY_API_SCRIPT, 'batch-detail', { batchId }));
      } catch (error) {
        writeJsonResponse(res, 500, {
          message: `Failed to read quality batch "${batchId}" from DuckDB.`,
          detail: error instanceof Error ? error.message : String(error),
        });
      }
      return;
    }

    next();
  };
}

function masterDataApiPlugin(): Plugin {
  const middleware = createMasterDataApiMiddleware();
  return {
    name: 'master-data-api',
    configureServer(server) {
      server.middlewares.use(middleware);
    },
    configurePreviewServer(server) {
      server.middlewares.use(middleware);
    },
  };
}

export default defineConfig({
  plugins: RUNTIME_API_ORIGIN ? [react()] : [react(), masterDataApiPlugin()],
  server: {
    host: '0.0.0.0',
    port: 5173,
    proxy: RUNTIME_API_ORIGIN
      ? {
          '/api/master-data': {
            target: RUNTIME_API_ORIGIN,
            changeOrigin: true,
          },
          '/api/points': {
            target: RUNTIME_API_ORIGIN,
            changeOrigin: true,
          },
          '/api/indicators': {
            target: RUNTIME_API_ORIGIN,
            changeOrigin: true,
          },
          '/api/quality': {
            target: RUNTIME_API_ORIGIN,
            changeOrigin: true,
          },
        }
      : undefined,
  },
});
