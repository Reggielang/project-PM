import type { UiSnapshot } from '../api/types';
import fixture from './board-fixture.json';

export const snapshot = fixture as UiSnapshot;
export const bootstrap = snapshot.context.bootstrap;
