import { riai698Config } from '../config/test.config';

import { assertSingleFileContract, ingestDocuments } from './riai698.shared';

/**
 * RIAI-698: Single File Ingestion Integration Tests
 * Security: Validates tenant-scoped request headers and ingestion traceability fields.
 * Green Software: Uses one upload per test with shared helpers to avoid redundant processing.
 */
describe('RIAI-698 - Single File Ingestion', () => {
  it.each(riai698Config.singleFileCases)(
    '$testCaseId Given a single $fileLabel file When ingestion API is called Then one ingestion_id with status is returned',
    async ({ fileName }) => {
      const response = await ingestDocuments([fileName], { batchMode: false });
      assertSingleFileContract(response, fileName);
    }
  );
});
