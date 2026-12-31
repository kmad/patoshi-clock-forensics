"""Fetch pinned public archival inputs or verify existing copies. Stdlib only."""
from pathlib import Path
from hashlib import sha256
from urllib.request import urlopen
import argparse
folder=Path(__file__).resolve().parents[1]/'data'
records=[
('blocks_0_70000.csv','Szpili/patoshi-forensics','4195e61c6cf6f5b3b3a52a4e9c8e264bb2bbc979','data/blocks_0_70000.csv','91fff5d036af03a85dabfb537b217fb20cf6d39cdfd70f7c959899ef905e93f4'),
('headers.bin','zakkeasterbrook/-patoshi-timing-audit','c300aa0afb6710823ffdebd4434ffa046eac1aa9','data/headers_0_49999.bin','b9e200ba15c904e05283461469d5582a9580df15ff842436576a7490454b03ec'),
('long.bin','molecular/blockchain_headers','61a33bc173ebf6cb509b806b2a27243bbe3df52a','blockchain_headers','7d5ee1f9d9ffbda7d2f42fd0bae843d48f9cb76025e433f70fd6b80ceac56720'),
('sample.dat','msgul/btcbp','44dda2ff8192ca5cdf39aa1c46e30fc9d2f26949','blocks/blk00000.dat','4f755fb7874c537ee061ab77ef0d3a347f9b2e520e345df3f44c7e0f5054ee57'),
('lopp.php','jlopp/bitcoin-utils','fad3dc460e935d9eccefd6c5864695d91f3b2721','findPatoshiMiningStreaks.php','0063a387a4e9b29769d56bf20b5990e3a0e02f6dc37aad15a997dd4bd556ec84'),
('gpoet.csv','GPoet/patoshi-check','557d277a12a9ab8e7d622f20fb6e3f93180a1b86','dataset/patoshi-blocks.csv','226185b6b2783453a8885ae8c7944b3f41106891a9a77e2de60facd403c0be3f'),
('anchor-inputs.csv','mnardit/pizza-day-trace','c75f255e30cdfb3c70d9086a8ff27e8c236f8c39','data/processed/anchor-inputs.csv','d2750dacac20f67a5dacdd7b20cd6b2ae69e50a202a13a0348aeb948d4e4d261')]
def fetch(download=False):
    folder.mkdir(exist_ok=True)
    for name,repo,commit,path,digest in records:
        f=folder/name
        if not f.exists() and download:
            url=f'https://raw.githubusercontent.com/{repo}/{commit}/{path}'
            print('Fetching',url)
            with urlopen(url,timeout=120) as fd:
                content=fd.read()
            if sha256(content).hexdigest()!=digest:raise ValueError('Bad checksum for '+name)
            with f.open('xb') as fp:fp.write(content)
        if sha256(f.read_bytes()).hexdigest()!=digest:raise ValueError('Bad checksum for '+name)
        print(name,'OK')
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--download',action='store_true',help='Download missing files, then verify checksums')
    fetch(parser.parse_args().download)
