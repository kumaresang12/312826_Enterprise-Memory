import { riai698Config } from '../config/test.config';

import { assertBatchPartialFailureContract, ingestDocuments } from './riai698.shared';

/**
 * RIAI-698: Batch Mode Handling Integration Tests
 * Security: Validates partial-failure handling without dropping successful file ingestions.
 * Green Software: Uses one compact batch request with deterministic cleanup of temporary test artifact.
 */
describe('RIAI-698 - Batch Mode Handling', () => {
  /**
   * Scenario 9
   * Given batch mode is enabled
   * When one or more files fail ingestion (corrupted file)
   * Then successful files are still ingested
   * And failures are reported per file without aborting the entire batch
   * And metadata contains only 2 ingestion IDs for the 2 successfully ingested files
   */
  it('TC_69809_001 should continue ingesting valid files and report failed files in same batch', async () => {
    const validFiles = riai698Config.batchPartialFailureScenario.validFiles;
    const failingFileName = riai698Config.batchPartialFailureScenario.failingFileName;

    // Upload 3 documents: 2 valid files + 1 corrupted PDF
    // SOP_Very_Large_Unique_Test_File.pdf is corrupted and won't ingest
    // Only 2 documents will be successfully ingested with 2 ingestion IDs
    const batchFiles = [...validFiles, failingFileName];
    const response = await ingestDocuments(batchFiles, { batchMode: true });

    assertBatchPartialFailureContract(
      response,
      batchFiles.length,
      [...validFiles],
      failingFileName
    );
  }, 240000);
});
