"""Resolve released source URLs through reviewed GitHub ownership transfers."""
import json
import re
from package import ROOT, require


def load_transfers():
    data = json.loads((ROOT / 'registry/approved-owner-transfers.json').read_bytes())
    previous, current = data['previousOwner'], data['owner']
    require(all(re.fullmatch(r'[A-Za-z0-9-]+', owner) for owner in (previous, current))
            and previous.casefold() != current.casefold(), 'Invalid GitHub source owner transfer')
    names = data['repositories']
    require(all(re.fullmatch(r'[A-Za-z0-9_-][A-Za-z0-9_.-]*', name) and type(repo_id) is int and repo_id > 0
                for name, repo_id in names.items()), 'Invalid transferred repository name or ID')
    require(len(names) == len({name.casefold() for name in names}) == len(set(names.values())),
            'Duplicate repository in approved owner transfers')
    return {f'https://github.com/{previous}/{name}'.casefold(): f'https://github.com/{current}/{name}'
            for name in names}


TRANSFERS = load_transfers()


def canonical_repository(repository):
    return TRANSFERS.get(repository.casefold(), repository)
