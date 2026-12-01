// Stand-ins for the company classes (ServiceBase, WFF, FBU, ToastService, FormBlock): TEST DOUBLES for tsc --noEmit only.
export class ServiceBase {
  protected readonly router = { url: '/', navigate: async (commands: unknown[], extras?: unknown): Promise<boolean> => { void commands; void extras; return true; },
    routerState: { snapshot: { root: { queryParamMap: { keys: [] as string[], get: (name: string): string | null => { void name; return null; } } } } } };
  protected url(path: string): string { return path; }
  get modName(): string { return this.router.url; }
}
export const WFF = {
  err(title: string, error: unknown): void { void title; void error; },
  debug(name: string, value: unknown): void { void name; void value; },
  trim(value: string, chars?: string): string { void chars; return value; },
};
export class ToastService {
  success(title: string, detail: string, history?: boolean, life?: number): void { void title; void detail; void history; void life; }
  warning(title: string, detail: string, history?: boolean, life?: number): void { void title; void detail; void history; void life; }
  danger(title: string, detail: string, history?: boolean, life?: number): void { void title; void detail; void history; void life; }
}
export class FormBlocksComponent {}
export namespace FormBlock { export type Structure = Record<string, unknown>; }
export class FBU {
  static modifyStructure<T extends FormBlock.Structure | FormBlock.Structure[]>(structures: T, searchKey: keyof FormBlock.Structure,
                                                                                searchVal: unknown, modifyKey: keyof FormBlock.Structure,
                                                                                modifyVal: unknown): T {
    const one = (s: FormBlock.Structure): FormBlock.Structure => s[searchKey] === searchVal ? { ...s, [modifyKey]: modifyVal } : s;
    return (Array.isArray(structures) ? structures.map(one) : one(structures as FormBlock.Structure)) as T;
  }
}
