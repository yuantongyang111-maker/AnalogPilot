"""Fixed small-data alternatives; existing v1 models are kept byte-identical."""
import time
import warnings
import numpy as np
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.exceptions import ConvergenceWarning
from sklearn.gaussian_process import GaussianProcessRegressor
from sklearn.gaussian_process.kernels import ConstantKernel,RBF,WhiteKernel
from sklearn.linear_model import Ridge
from sklearn.preprocessing import PolynomialFeatures
from sklearn.svm import SVR
from .models import PerformanceSurrogate


class StructuredSurrogate(PerformanceSurrogate):
    VARIANTS=('matern','rbf','log_rbf','residual_rbf','extra_trees','svr')
    def __init__(self,variant='log_rbf',seed=0):
        super().__init__('gp',seed)
        if variant not in self.VARIANTS:raise ValueError('Unknown fixed surrogate variant')
        self.variant=variant
        self.interval_radius=None

    def _features(self,x):
        x=np.atleast_2d(np.asarray(x,dtype=float))
        if x.shape[1]!=5 or not np.isfinite(x).all() or (x<0).any() or (x>1).any():
            raise ValueError('Expected finite normalized SMC five-variable inputs in[0,1]')
        if self.variant in ('log_rbf','residual_rbf','svr'):
            low=np.array([.5,16,8,5e-6,1]);high=np.array([3.,48,24,60e-6,8])
            return (np.log(low+x*(high-low))-np.log(low))/(np.log(high)-np.log(low))
        return x

    def fit(self,x,y,x_val=None,y_val=None):
        start=time.perf_counter();self.x_train_unit_=np.asarray(x,dtype=float).copy()
        fx=self._features(x);y=np.asarray(y,dtype=float)
        if y.shape!=(len(fx),5) or not np.isfinite(y).all() or (y[:,[1,3]]<=0).any():
            raise ValueError('Five finite targets and positive bandwidth/power required')
        if self.variant=='matern':return super().fit(fx,y,x_val,y_val)
        yy=self._transform(y);self.y_mean=yy.mean(axis=0);self.y_std=np.maximum(yy.std(axis=0),1e-8)
        target=(yy-self.y_mean)/self.y_std;self.fit_warnings=[];self.trend=None
        if self.variant=='extra_trees':
            self.forest=ExtraTreesRegressor(n_estimators=300,min_samples_leaf=1,max_features=1.,n_jobs=1,random_state=self.seed).fit(fx,target)
        elif self.variant=='svr':
            self.models=[SVR(C=50.,epsilon=.005,gamma=.5).fit(fx,target[:,j]) for j in range(5)]
        else:
            if self.variant=='residual_rbf':
                self.polynomial=PolynomialFeatures(2,include_bias=False)
                px=self.polynomial.fit_transform(fx);self.trend=Ridge(alpha=.001).fit(px,target)
                target=target-self.trend.predict(px)
            self.models=[]
            for j in range(5):
                kernel=ConstantKernel(1.,(1e-3,1e3))*RBF(np.ones(5),(.03,30.))+WhiteKernel(1e-4,(1e-8,.2))
                gp=GaussianProcessRegressor(kernel,alpha=1e-8,n_restarts_optimizer=1,random_state=self.seed)
                with warnings.catch_warnings(record=True) as caught:
                    warnings.simplefilter('always',ConvergenceWarning);gp.fit(fx,target[:,j])
                self.fit_warnings.extend(str(w.message) for w in caught);self.models.append(gp)
        self.fit_s=time.perf_counter()-start
        return self

    def predict(self,x,return_interval=False,use_calibration=True):
        fx=self._features(x)
        if self.variant=='matern':
            raw=super().predict(fx,return_interval)
            values=raw[0] if return_interval else raw
        else:
            mean=self.forest.predict(fx) if self.variant=='extra_trees' else np.column_stack([m.predict(fx) for m in self.models])
            if self.trend is not None:mean=mean+self.trend.predict(self.polynomial.transform(fx))
            values=self._inverse(mean)
        if not return_interval:return values
        if use_calibration and self.interval_radius is not None:
            return values,values-self.interval_radius,values+self.interval_radius
        if self.variant=='matern':return raw
        if self.variant in ('svr','extra_trees'):raise ValueError('Point model needs explicit independent residual calibration for intervals')
        std=np.column_stack([m.predict(fx,return_std=True)[1] for m in self.models])
        return values,self._inverse(mean-1.96*std),self._inverse(mean+1.96*std)
