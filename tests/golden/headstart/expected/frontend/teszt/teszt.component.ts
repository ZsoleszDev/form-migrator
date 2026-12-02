// CREATE_ONCE: szerkeszthető képernyő. Migrációs részletek: MIGRATION_NOTES.md.
import { Component, inject } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { FormGroup } from '@angular/forms';
import { EMPTY, catchError, tap } from 'rxjs';
// TODO: importáld a saját csomagodból: ToastService (config: toast_service_import_path).
// TODO: importáld a saját csomagodból: ServiceBase, WFF, FBU (java-imports.json).
import { WfTable } from '../wf-table';
// TODO: importáld a saját csomagodból: FormBlocksComponent és FormBlock.Structure.

@Component({
  selector: 'app-teszt',
  standalone: true,
  imports: [FormBlocksComponent, WfTable],
  template: `
    <ank-form-block [formStructure]="structures['vElekAdlap']" (formGroupGenerated)="onFormGroupGenerated('vElekAdlap', $event)" />
    <wf-table [value]="aitRows" [columns]="aitColumns" [rows]="15" [(selection)]="aitSelection" />
    <ank-form-block [formStructure]="structures['cgnvW011']" (formGroupGenerated)="onFormGroupGenerated('cgnvW011', $event)" />
  `,
})
export class TesztComponent extends ServiceBase {
  protected readonly toast = inject(ToastService);
  protected readonly toastLife = { success: 3000, warning: 8000, danger: 6000 };
  private readonly http = inject(HttpClient);

  // A FormBlock-régiók FormGroupjai (onFormGroupGenerated).
  protected readonly forms: Record<string, FormGroup> = {};

  protected readonly structures: Record<string, FormBlock.Structure[]> = {
    vElekAdlap: [
      { type: 'dropdown', ownId: 'V_ELEK_ADLAP.UBI_INPTIP_KOD', formControlName: 'ubiInptipKod', labelText: 'Adatlap típus', col: '3', options: [], optionLabel: 'label', optionValue: 'value' },
      { type: 'text', ownId: 'V_ELEK_ADLAP.UBI_INPTIP_KOD_NEV', formControlName: 'ubiInptipKodNev', labelText: 'Megnevezés', col: '9', readonly: true, maxLenght: 80 },
      { type: 'label', ownId: 'V_ELEK_ADLAP.L_URES_1', labelText: '', col: '12' },
      { type: 'calendar', ownId: 'V_ELEK_ADLAP.DATUM_TOL', formControlName: 'datumTol', labelText: 'Dátum', col: '5', dateFormat: 'yy.mm.dd', showIcon: true, showTime: true },
      { type: 'label', ownId: 'V_ELEK_ADLAP.L_URES_2', labelText: '', col: '2' },
      { type: 'label', ownId: 'V_ELEK_ADLAP.DATUM_IG#separator', labelText: '-', col: '1' },
      { type: 'calendar', ownId: 'V_ELEK_ADLAP.DATUM_IG', formControlName: 'datumIg', labelText: '', col: '4', dateFormat: 'yy.mm.dd', showIcon: true, showTime: true },
      { type: 'checkBox', ownId: 'V_ELEK_ADLAP.UBI_E04', formControlName: 'ubiE04', labelText: 'Elektronikus', col: '12', binary: true },
    ],
    cgnvW011: [
      { type: 'button', ownId: 'CGNV$W01_1.PB_RESZLETEK', labelText: 'Részletek', col: '2', colBefore: '10', btnSeverity: 'primary', onClick: () => this.onPbReszletekClick() },
    ],
  };

  // A lenyíló listák utolsó LOV-kérésének paraméterei: újra csak változáskor kér.
  protected readonly migrationLovRequests: Record<string, string> = {};

  // AIT: a táblázat oszlopai, sorai (a backend DTO-mezőivel) és a kiválasztott sor.
  protected readonly aitColumns = [
    { field: 'aitKulcs', header: 'Kulcs', width: '20.0%' },
    { field: 'aitTipus', header: 'Típus', width: '20.0%' },
    { field: 'aitStatus', header: 'Státusz', width: '10.0%' },
    { field: 'aitMegj', header: 'Megjegyzés', width: '50.0%' },
  ];
  protected aitRows: Record<string, unknown>[] = [];
  protected aitSelection: Record<string, unknown> | null = null;

  constructor() {
    super();
  }

  aitUpdate(body: unknown) {
    return this.http.put<any>(this.url('ait/update'), body).pipe(
      tap(res => WFF.debug(this.modName + '.aitUpdate', res)),
      catchError(error => {
        WFF.err('Hiba', error);
        return EMPTY;
      }),
    );
  }

  aitSearch(body: unknown) {
    return this.http.post<any>(this.url('ait/query/search'), body).pipe(
      tap(res => WFF.debug(this.modName + '.aitSearch', res)),
      catchError(error => {
        WFF.err('Hiba', error);
        return EMPTY;
      }),
    );
  }

  lovInptip(body: unknown) {
    return this.http.post<any>(this.url('lov/inptip'), body).pipe(
      tap(res => WFF.debug(this.modName + '.lovInptip', res)),
      catchError(error => {
        WFF.err('Hiba', error);
        return EMPTY;
      }),
    );
  }

  commitForm(body: unknown) {
    return this.http.post<any>(this.url('commit'), body).pipe(
      tap(res => WFF.debug(this.modName + '.commitForm', res)),
      catchError(error => {
        WFF.err('Hiba', error);
        return EMPTY;
      }),
    );
  }

  // A FormBlock elkészítette a régió FormGroupját.
  protected onFormGroupGenerated(region: string, group: FormGroup): void {
    this.forms[region] = group;
    // A lenyíló listák opciói: betöltés, és újra, ha egy általuk olvasott mező értéke változik.
    if (region === 'vElekAdlap') {
      this.loadUbiInptipKodOptions();
    }
  }

  // CGNV$W01_1.PB_RESZLETEK
  protected onPbReszletekClick(): void {
    this.aitSearch({
      criteria: { vElekAdlapUbiInptipKod: /* frm-input:71e4d51a482d8706a0dc */ (this.forms['vElekAdlap']?.getRawValue()?.['ubiInptipKod'] ?? null) /* /frm-input:71e4d51a482d8706a0dc */ },
      offset: 0,
      limit: 200,
    }).subscribe(res => {
      this.aitRows = res.rows ?? [];
      this.migrationMoreRows('AIT', res);
    });
  }

  // V_ELEK_ADLAP.UBI_INPTIP_KOD lenyíló listája (INPTIP): az opciók a LOV-végpont sorai (érték: a mezőbe visszaadott oszlop,
  // felirat: a sor oszlopai). Csak akkor kér újra, ha a lista paraméterei változtak.
  protected loadUbiInptipKodOptions(): void {
    const parameters = {};
    const request = JSON.stringify(parameters);
    if (this.migrationLovRequests['V_ELEK_ADLAP.UBI_INPTIP_KOD'] === request) {
      return;
    }
    this.migrationLovRequests['V_ELEK_ADLAP.UBI_INPTIP_KOD'] = request;
    this.lovInptip({ term: '', limit: 500, parameters }).subscribe(res => {
      const rows = (res?.rows ?? []) as Record<string, unknown>[];
      const options = rows.map(row => ({
        label: Object.values(row).filter(v => v != null && v !== '').join(' – '), value: row['KOD'],
      }));
      this.migrationMoreRows('V_ELEK_ADLAP.UBI_INPTIP_KOD', { hasMore: rows.length >= 500 });
      // az űrlapblokk csak a teljesen felülírt szerkezetet veszi észre: FBU.modifyStructure cseréli le
      this.structures['vElekAdlap'] = FBU.modifyStructure(this.structures['vElekAdlap'] ?? [], 'ownId', 'V_ELEK_ADLAP.UBI_INPTIP_KOD',
        'options', options);
    });
  }

  // A lekérdezés legfeljebb annyi rekordot kér, amennyit a képernyő mutat (táblázat: 200, űrlap: 1); ha több
  // van, szól (a Forms görgetéssel hozná a továbbiakat).
  protected migrationMoreRows(block: string, res: { hasMore?: boolean } | null): void {
    if (res?.hasMore) {
      this.toast.warning('Lekérdezés', block + ': több rekord van, mint amennyi megjelent; szűkítsd a feltételt.', false, this.toastLife.warning);
    }
  }
}
