import { riai698Config } from '../config/test.config';

import { assertSingleFileContract, getIngestionById, ingestDocuments } from './riai698.shared';

/**
 * RIAI-698: Reliability & Performance Integration Tests
 * Security: Verifies successful responses and retrievability to reduce risk of silent data loss.
 * Green Software: Runs bounded iterations configured by env to limit resource consumption.
 */
describe('RIAI-698 - Reliability & Performance', () => {
  /**
   * Scenario 14
   * Given normal system load
   * When ingestion is executed
   * Then API responds within SLA
   * And ingestion is reliable without silent data loss
   */
  it('TC_69814_001 should meet SLA and persist all ingestions without silent loss', async () => {
    const iterations = Math.max(1, riai698Config.reliabilityIterations);
    const slaMs = Math.max(1000, riai698Config.reliabilitySlaMs);
    const fileName = riai698Config.singleFileCases[2].fileName;

    const ingestionIds: string[] = [];

    for (let index = 0; index < iterations; index += 1) {
      const startedAt = Date.now();
      const response = await ingestDocuments([fileName], { batchMode: false });
      const elapsedMs = Date.now() - startedAt;

      assertSingleFileContract(response, fileName);
      expect(elapsedMs).toBeLessThanOrEqual(slaMs);

      ingestionIds.push(response.data.ingestion_id as string);
    }

    expect(new Set(ingestionIds).size).toBe(iterations);

    for (const ingestionId of ingestionIds) {
      const lookupResponse = await getIngestionById(ingestionId, {
        tenantId: riai698Config.tenantId,
        classificationContext: riai698Config.classificationContext,
        language: riai698Config.language,
      });

      expect(lookupResponse.status).toBe(200);
      expect(lookupResponse.data.ingestion_id).toBe(ingestionId);
      expect(typeof lookupResponse.data.status).toBe('string');
      expect((lookupResponse.data.status || '').length).toBeGreaterThan(0);
    }
  }, 300000);
});
