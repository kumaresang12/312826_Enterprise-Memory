import { riai698Config } from '../config/test.config';

import { assertErrorResponseContract, ingestDocumentsWithHeaderOverrides } from './riai698.shared';

/**
 * RIAI-698: Error Handling Integration Tests
 * Security: Verifies errors return structured information without exposing ambiguous responses.
 * Green Software: Uses a compact negative test via shared helper to minimize redundant setup.
 */
describe('RIAI-698 - Error Handling', () => {
  /**
   * Scenario 11
   * Given an invalid request or system failure
   * When the API returns an error
   * Then response includes HTTP status code, error code, and human-readable error message
   */
  it('TC_69811_001 should return structured 4xx error contract for invalid request', async () => {
    const response = await ingestDocumentsWithHeaderOverrides(
      [riai698Config.singleFileCases[2].fileName],
      {
        batchMode: false,
        omitHeaders: ['tenant-id'],
      }
    );

    assertErrorResponseContract(response, { expectedStatusFamily: 4 });
  }, 120000);
});
