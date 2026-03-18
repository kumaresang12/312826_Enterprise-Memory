# QATests API Test Suite

API integration tests for QATests service using Jest + TypeScript.

---

## 🚀 Quick Start

### 1. Install Dependencies

```bash
pnpm install
```

### 2. Run Tests

```bash
# Run all tests
pnpm test:api --runInBand

# Run specific suite
pnpm test:api "packages/enterprise-memory/QATests/RIAI-698" --runInBand

# Run specific file
pnpm test:api "packages/enterprise-memory/QATests/RIAI-698/singleFileIngestion.integration.spec.ts" --runInBand
```

## 📁 Project Structure

```
EM_QA_packages/enterprise-memory/QATests/
├── config/
│   └── test.config.ts          # All test configuration (API URL, timeouts, etc.)
├── utils/
│   ├── apiClient.ts            # Pre-configured axios instance
│   └── fileHelper.ts           # File utilities
└── RIAI-698/
    ├── RIAI-698/               # Ingestion tests
    └── testData/               # Test files (PDF, DOCX, TXT)
```

---

## ⚙️ Configuration

All config is in **`packages/enterprise-memory/QATests/config/test.config.ts`**
(committed to git):

```typescript
export const baseConfig = {
  baseURL: 'http://enterprise-memory-alb-637400013.us-east-1.elb.amazonaws.com',
  timeout: 120000, // 2 minutes
};

export const riai698Config = {
  /* Ingestion settings */
};
```

**To change test environment:** Edit `baseConfig.baseURL` in `test.config.ts`.

---

## 🧪 Running Tests

```bash
# All tests (run serially to avoid conflicts)
pnpm test:api --runInBand

# Specific suite
pnpm test:api "packages/enterprise-memory/QATests/RIAI-698" --runInBand

# Watch mode (re-run on changes)
pnpm test:api:watch

# With coverage
pnpm test:api:coverage --runInBand

# Single test by name pattern
pnpm test:api --testNamePattern="ingestion" --runInBand

# Enable verbose API logging (off by default)
DEBUG_API=true pnpm test:api --runInBand
```

> **Note:** `--runInBand` runs tests serially (not in parallel). This is
> required for integration tests that share resources like API endpoints and
> databases to avoid race conditions and conflicts.

> **Verbose Logging:** Set `DEBUG_API=true` to enable detailed request/response
> logging. By default, logging is disabled to reduce CI log noise and improve
> performance in long-running test suites.

---

## 🐛 Debugging in VS Code

1. Open the test file
2. Press **F5**
3. Select "Debug Current Test File"
4. Set breakpoints by clicking left of line numbers

---

## ✍️ Writing New Tests

### Basic Template

```typescript
import { apiClient } from '../utils/apiClient';
import { riai698Config } from '../config/test.config';

describe('My Feature', () => {
  it('should do something', async () => {
    // Arrange
    const data = { tenant_id: riai698Config.tenantId };

    // Act
    const response = await apiClient.post('/v1/endpoint', data);

    // Assert
    expect(response.status).toBe(200);
    expect(response.data).toHaveProperty('id');
  });
});
```

### File Upload Test

```typescript
import FormData from 'form-data';
import * as fs from 'fs';
import * as path from 'path';

it('should upload file', async () => {
  const formData = new FormData();
  const filePath = path.join(riai698Config.testDataDir, 'sample.txt');
  formData.append('file', fs.createReadStream(filePath));
  formData.append('tenant_id', riai698Config.tenantId);

  const response = await apiClient.post('/v1/ingestions', formData, {
    headers: formData.getHeaders(),
  });

  expect(response.status).toBe(200);
});
```

---

## 🔧 Troubleshooting

### Tests Timeout

```typescript
// At top of test file
jest.setTimeout(60000); // 60 seconds
```

### Connection Errors

- Check `baseConfig.baseURL` in
  `packages/enterprise-memory/QATests/config/test.config.ts`
- Verify service is running
- Check network/VPN connection

### Module Not Found

```bash
pnpm install              # Reinstall dependencies
pnpm test:api --clearCache  # Clear Jest cache
```

### TypeScript Errors

```bash
npx tsc --noEmit          # Check for type errors
```

Press `Ctrl+Shift+P` → "TypeScript: Restart TS Server" in VS Code

### Linting Errors

```bash
pnpm lint --fix           # Auto-fix ESLint issues
```

---

## 📋 Common Commands

```bash
pnpm install                           # Install dependencies
pnpm test:api --runInBand              # Run all tests (serially)
pnpm test:api:watch                    # Watch mode
pnpm test:api:coverage --runInBand     # With coverage
pnpm lint                              # Check code style
pnpm lint --fix                        # Fix code style
npx tsc --noEmit                       # Type check
```

---

## 🎯 Key Points

- ✅ **No .env setup needed** - Config is committed to git
- ✅ **Type-safe** - TypeScript + IntelliSense
- ✅ **Shared utilities** - Use `apiClient` from `utils/`
- ✅ **Centralized config** - Edit `test.config.ts` for all suites
- ✅ **Test data** - Files are in `RIAI-698/testData/`

---

## 📚 Tech Stack

- **Jest** - Test framework
- **TypeScript** - Type safety
- **Axios** - HTTP client
- **Node.js** 20+ - Runtime

> See [package.json](../package.json) for current dependency versions.

---

## 📝 Test Report Generation

To generate a human-friendly HTML test report after running tests:

```bash
# Run all tests and generate HTML report
pnpm run test:api:html
```

- The XML report will be saved to `QATests-results/output.xml`.
- The HTML report will be saved to `QATests-results/report.html`.
- Open `QATests-results/report.html` in your browser to view results.

You can also run tests for a specific suite and then generate the report
manually:

```bash
pnpm test:api "packages/enterprise-memory/QATests/RIAI-698" --runInBand
pnpm exec xunit-viewer --results=QATests-results/output.xml --output=QATests-results/report.html
```
