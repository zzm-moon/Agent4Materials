import numpy as np

from legacy_adapter import CuLegacyDeepPot


class CuLegacyBoxShapeDeepPot(CuLegacyDeepPot):
    def _prepare_feed_dict(self, coords, cells, atom_types, fparam=None,
                           aparam=None, atomic=False, efield=None):
        feed, atom_order = super()._prepare_feed_dict(
            coords, cells, atom_types, fparam=fparam, aparam=aparam, atomic=atomic, efield=efield)
        if self.t_box.shape.as_list() != [None, 9]:
            raise ValueError('Candidate only supports the audited legacy box shape [None, 9]')
        atom_count, frame_count = self._get_natoms_and_nframes(coords, atom_types)
        box_values = np.asarray(feed[self.t_box])
        if atom_count != len(atom_types) or box_values.size != frame_count * 9:
            raise ValueError('Inconsistent atom or frame count in the prepared feed')
        feed[self.t_box] = box_values.reshape(frame_count, 9)
        return feed, atom_order
