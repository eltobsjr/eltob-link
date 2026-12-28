// O painel de uma extensão quando ela é aberta fora da Barra lateral: o mesmo contrato, dentro do menu do botão dela no GNOME.
// Com a Moldura ligada quem mostra é a ilha, e este menu não chega a abrir.
// Arquivo compartilhado: a origem é ~/dev/linux/eltob-ui/ui (copiado por `eltob sincroniza`).
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Cesto} from './base.js';
import * as P from './pecas.js';

const ATUALIZA_MS = 1000, FOLGA = 48;

export class Janela {
    /**
     * `dono`: o indicador, onde a Barra lateral procura o contrato (`eltobPainel`). `menu`: o PopupMenu dele; o que já houver
     * ali fica escondido enquanto o painel está aberto. `id`: o da extensão em extensoes.json. `cores`: as do tema.js.
     * `contrato()`: o de docs/contrato.md, montado com as peças desta extensão.
     */
    constructor({dono, menu = dono.menu, id, nome, cores, contrato}) {
        Object.assign(this, {_dono: dono, _menu: menu, _nome: nome, _curto: false});
        this._contrato = () => Object.assign(contrato(), {id, pecas: P});
        this.pinta(cores);
        this._classes = `em-janela em-de-${id}`;
        this._cesto = new Cesto();
        // sempre presente: menu vazio o GNOME nem abre
        this._casa = new St.Bin({x_expand: true, visible: true});
        menu.box.add_child(this._casa);
        menu.connectObject('open-state-changed', (_m, on) => {
            if (on)
                this._monta();
            else
                this._desmonta();
        }, 'destroy', () => (this._menu = null), this);
    }

    /** Cores novas: um contrato novo faz a barra refazer a ilha e o painel. */
    pinta(cores) {
        P.pinta(cores);
        this._meu = null;       // o contrato guarda estado (a página aberta): é um só até as cores mudarem
        this._faz = this._dono.eltobPainel = () => this._contrato();
        this.refaz();
    }

    _monta() {
        this._desmonta(false);
        const c = this._meu ??= this._contrato(), box = this._menu.box;
        this._vivos = c;
        this._escondidos = box.get_children().filter(a => a !== this._casa && a.visible);
        this._escondidos.forEach(a => a.hide());
        box.add_style_class_name(this._classes);
        const corpo = P.coluna('em-corpo'), nivel = this._curto && c.menu ? 1 : 2, pagina = c.pagina?.();
        const volta = pagina ? () => c.volta(this) : null;
        const [topo] = P.cabecalho(pagina ?? this._nome, {volta,
            montar: nivel === 2 && c.montar ? () => {
                this.fecha();
                c.montar();
            } : null,
            troca: c.menu && c.tudo ? [nivel === 2 ? 'Menos' : 'Tudo', () => {
                this._curto = nivel === 2;
                this.refaz();
            }] : null});
        corpo.add_child(topo);
        try {
            this._vivo = c[nivel === 2 && c.tudo ? 'tudo' : 'menu'](corpo, this) ?? null;
        } catch (e) {
            logError(e, `Eltob: painel de ${this._nome}`);
            corpo.add_child(P.paragrafo('Não foi possível montar este painel.'));
        }
        P.encosta(corpo);
        const tela = Main.layoutManager.findMonitorForActor(this._menu.sourceActor) ?? Main.layoutManager.primaryMonitor;
        const w = Math.min(c.larguras[nivel] ?? c.larguras[0], tela.width - 2 * FOLGA);
        const rolo = new St.ScrollView({style_class: 'em-janela-corpo', hscrollbar_policy: St.PolicyType.NEVER, overlay_scrollbars: true,
            child: corpo, clip_to_allocation: true});
        this._casa.set_child(rolo);
        corpo.set_width(w);
        this._corpo = corpo;
        const mede = () => {
            const h = Math.ceil(corpo.get_preferred_height(w)[1]), cabe = Math.min(h, tela.height - 2 * FOLGA);
            rolo.vscrollbar_policy = h > cabe ? St.PolicyType.AUTOMATIC : St.PolicyType.NEVER;
            rolo.set_size(w, cabe);
        };
        this._mede = mede;
        this.atualiza();
        this._cesto.repete(ATUALIZA_MS, () => this.atualiza());
        this._cesto.espera(30, mede);
        if (this._teclado)
            corpo.navigate_focus(null, St.DirectionType.TAB_FORWARD, false);
        this._teclado = false;
    }

    /** `fim`: o painel fechou, e não só vai ser montado de novo. */
    _desmonta(fim = true) {
        this._cesto.esvazia();
        this._cesto = new Cesto();
        try {
            this._vivo?.fecha?.();
            if (fim)
                this._vivos?.aoFechar?.();
        } catch (e) {
            logError(e, `Eltob: ao fechar ${this._nome}`);
        }
        this._vivo = this._vivos = this._mede = this._corpo = null;
        if (!this._menu)
            return;
        this._casa.get_child()?.destroy();
        this._menu.box.remove_style_class_name(this._classes);
        this._escondidos?.forEach(a => a.show());
        this._escondidos = null;
    }

    // ---- o que os contratos chamam; a mesma forma do painel da barra ----

    get aberta() {
        return !!this._corpo;
    }

    atualiza() {
        if (!this._corpo)
            return;
        try {
            (typeof this._vivo === 'function' ? this._vivo : this._vivo?.atualiza)?.();
        } catch (e) {
            logError(e, `Eltob: atualização de ${this._nome}`);
            this._vivo = this._vivo?.fecha ? {fecha: this._vivo.fecha} : null;
        }
        this._mede?.();
    }

    logoAtualiza() {
        this._cesto.espera(120, () => this.atualiza());
    }

    refaz() {
        if (!this._corpo)
            return;
        const foco = global.stage.get_key_focus();
        this._teclado = !!foco && this._corpo.contains(foco);
        // o conteúdo que pediu a troca ainda está no meio do clique: monta depois dele
        this._cesto.espera(0, () => this._menu?.isOpen && this._monta());
    }

    vira() {
        this.refaz();
    }

    fecha() {
        this._menu?.close(true);
    }

    ator() {
        return this._menu?.sourceActor ?? null;
    }

    abreMenu(menu) {
        this.fecha();
        menu?.open?.();
    }

    destroy() {
        if (this._dono.eltobPainel === this._faz)
            delete this._dono.eltobPainel;
        this._desmonta();
        this._cesto.esvazia();
        this._menu?.disconnectObject(this);
        if (this._menu)
            this._casa.destroy();
        this._menu = null;
    }
}
