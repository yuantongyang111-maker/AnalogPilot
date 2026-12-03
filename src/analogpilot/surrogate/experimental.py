"""Fixed low-complexity candidate; standard additive kernels, not a new GP theory."""
import time
import warnings
import numpy as np
from sklearn.gaussian_process import GaussianProcessRegressor
from sklearn.gaussian_process.kernels import ConstantKernel,DotProduct,Matern,WhiteKernel
from .models import PerformanceSurrogate


class LinearMaternSurrogate(PerformanceSurrogate):
    def __init__(self,seed=42):
        super().__init__('gp',seed)

    def fit(self,x,y,x_val=None,y_val=None):
        started=time.perf_counter()
        x=np.asarray(x,dtype=float)
        transformed=self._transform(y)
        self.y_mean=transformed.mean(axis=0)
        self.y_std=np.maximum(transformed.std(axis=0),1e-8)
        target=(transformed-self.y_mean)/self.y_std
        self.models=[]
        self.fit_warnings=[]
        for col in range(target.shape[1]):
            kernel=(ConstantKernel(1.,(1e-3,1e3))*Matern(np.ones(x.shape[1]),
                    length_scale_bounds=(.03,30.),nu=2.5)
                    +ConstantKernel(1.,(1e-3,1e3))*DotProduct(sigma_0=0.,sigma_0_bounds='fixed')
                    +WhiteKernel(1e-4,(1e-8,.2)))
            model=GaussianProcessRegressor(kernel,alpha=1e-8,n_restarts_optimizer=1,random_state=self.seed)
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter('always')
                model.fit(x,target[:,col])
            self.fit_warnings.extend(str(w.message) for w in caught)
            self.models.append(model)
        self.fit_s=time.perf_counter()-started
        return self
