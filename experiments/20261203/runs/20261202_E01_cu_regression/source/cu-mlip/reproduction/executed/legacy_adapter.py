import deepmd
from deepmd.infer import DeepPot


class CuLegacyDeepPot(DeepPot):
    def __init__(self, model_file):
        if deepmd.__version__ != '2.1.0':
            raise RuntimeError('This adapter is scoped to the audited DeePMD-kit 2.1.0 runtime')
        super().__init__(model_file, auto_batch_size=False)

    def _get_tensor(self, tensor_name, attr_name=None):
        try:
            return super()._get_tensor(tensor_name, attr_name)
        except KeyError:
            if (tensor_name, attr_name) != ('o_descriptor:0', 't_descriptor'):
                raise
            self.t_descriptor = None
            return None

    def eval_descriptor(self, *args, **kwargs):
        if self.t_descriptor is None:
            raise NotImplementedError('This legacy graph has no descriptor export; no descriptor is fabricated')
        return super().eval_descriptor(*args, **kwargs)
