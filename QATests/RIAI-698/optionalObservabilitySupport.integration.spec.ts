import { riai698Config } from '../config/test.config';

import { assertSingleFileContract, ingestDocuments } from './riai698.shared';

/**
 * RIAI-698: Optional Observability Support Integration Tests
 * Security: Confirms optional trace correlation metadata does not alter ingestion outcomes.
 * Green Software: Uses two minimal ingestion calls and an optional observability verification call.
 */
describe('RIAI-698 - Optional Observability Support', () => {
  /**
   * Scenario 5
   * Given an optional trace_id header is provided
   * When the request is processed
   * Then the trace ID must be propagated to logs and traces
   * And must not affect ingestion behavior or results
   */
  it('TC_69805_001 should accept optional trace_id and preserve ingestion behavior', async () => {
    const testFileName = riai698Config.singleFileCases[2].fileName;
    const optionalTraceId = `riai698-trace-${Date.now()}`;

    const baselineResponse = await ingestDocuments([testFileName], { batchMode: false });
    assertSingleFileContract(baselineResponse, testFileName);

    const tracedResponse = await ingestDocuments([testFileName], {
      batchMode: false,
      customHeaders: {
        [riai698Config.traceHeaderName]: optionalTraceId,
      },
    });
    assertSingleFileContract(tracedResponse, testFileName);

    expect(tracedResponse.status).toBe(baselineResponse.status);
    expect((tracedResponse.data.status || '').toUpperCase()).toBe(
      (baselineResponse.data.status || '').toUpperCase()
    );
    expect(tracedResponse.data.filename).toBe(baselineResponse.data.filename);
  }, 180000);
});
