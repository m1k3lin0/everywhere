"""Prepara un'area e avvia il gioco usando esclusivamente il pacchetto ottenuto."""
from pathlib import Path
import sys,argparse,subprocess
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from bootstrap import configure_imports
configure_imports()
from world_builder.area_build import prepare_area
from world_builder.cli.prepare import REGIONS
from data_store.paths import PROJECT_ROOT

def argument_parser():
    """Espone area, sorgenti, ripresa e avvio del client senza impostazioni nascoste."""
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--name',default='san-giovanni-rotondo',help='Nome del pacchetto in data/prepared')
    p.add_argument('--region',choices=REGIONS,default='italy',help='Estratto Geofabrik da scaricare solo se assente')
    p.add_argument('--dataset',type=Path,help='Descrittore PBF gia registrato, anche di un altro paese')
    p.add_argument('--lat',type=float);p.add_argument('--lon',type=float)
    p.add_argument('--radius-km',type=float,default=1,help='Raggio attorno alle coordinate; default 1 km')
    group=p.add_mutually_exclusive_group();group.add_argument('--bbox',type=float,nargs=4,metavar=('SUD','OVEST','NORD','EST'))
    group.add_argument('--all',action='store_true',help='Prepara tutta la copertura del dataset; puo richiedere molto tempo')
    p.add_argument('--output',type=Path);p.add_argument('--flat',action='store_true',help='Prepara senza quote del terreno')
    p.add_argument('--no-download',action='store_true',help='Usa solo sorgenti gia presenti; segnala cio che manca')
    p.add_argument('--no-play',action='store_true',help='Prepara e termina senza aprire il gioco')
    p.add_argument('--force',action='store_true',help='Ricompila anche i chunk esistenti, oppure prepara una nuova revisione')
    p.add_argument('--plan',action='store_true',help="Conta i chunk dell'area senza elaborarli")
    p.add_argument('--diagnostics',action='store_true')
    return p

def main(argv=None):
    """Lascia i chunk completati su interruzione e pubblica il pacchetto solo alla fine."""
    p=argument_parser();args=p.parse_args(argv)
    try:
        import re
        if not re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}',args.name):raise ValueError('Nome: usa lettere, numeri, trattini e underscore')
        if (args.lat is None)!=(args.lon is None):raise ValueError('Indica insieme --lat e --lon')
        output=prepare_area(args)
        if args.plan:return 0
        command=[sys.executable,str(PROJECT_ROOT/'game-engine/play.py'),'--package',str(output)]
        if args.diagnostics:command.append('--diagnostics')
        print('Avvio successivo: '+subprocess.list2cmdline(command),flush=True)
        if not args.no_play:return subprocess.call(command,cwd=PROJECT_ROOT)
        return 0
    except KeyboardInterrupt:
        print('Interrotto: ripeti lo stesso comando per riprendere dai chunk completi.',file=sys.stderr);return 130
    except (OSError,ValueError,RuntimeError) as error:
        print(f'Preparazione fallita: {error}. I chunk completati restano disponibili per la ripresa.',file=sys.stderr);return 1

if __name__=='__main__':raise SystemExit(main())
