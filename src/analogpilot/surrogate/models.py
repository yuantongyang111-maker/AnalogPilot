"""Small fixed baselines. Validation is used for MLP stopping, never test data."""
from __future__ import annotations
import copy
import time
import warnings
import numpy as np
from sklearn.exceptions import ConvergenceWarning
from sklearn.gaussian_process import GaussianProcessRegressor
from sklearn.gaussian_process.kernels import ConstantKernel, Matern, WhiteKernel

TARGETS = ['gain_db','ugbw_hz','phase_margin_deg','power_mw','offset_v']


class PerformanceSurrogate:
    def __init__(self, kind='gp', seed=42):
        if kind not in ('gp','xgboost','mlp'):
            raise ValueError('Unknown surrogate')
        self.kind, self.seed = kind, seed

    def _transform(self,y):
        y = np.array(y,dtype=float,copy=True)
        y[:,[1,3]] = np.log10(y[:,[1,3]])
        return y

    def _inverse(self,y):
        y = np.array(y,dtype=float,copy=True)*self.y_std+self.y_mean
        y[:,[1,3]] = 10**y[:,[1,3]]
        return y

    def fit(self,x,y,x_val=None,y_val=None):
        start = time.perf_counter()
        y = self._transform(y)
        self.y_mean, self.y_std = y.mean(axis=0), np.maximum(y.std(axis=0),1e-8)
        target = (y-self.y_mean)/self.y_std
        self.fit_warnings = []
        if self.kind == 'gp':
            self.models = []
            for col in range(target.shape[1]):
                kernel = ConstantKernel(1.,(1e-3,1e3))*Matern(np.ones(x.shape[1]),
                         length_scale_bounds=(.03,30.),nu=2.5)+WhiteKernel(1e-4,(1e-8,.2))
                model = GaussianProcessRegressor(kernel,alpha=1e-8,n_restarts_optimizer=1,
                                                 random_state=self.seed)
                with warnings.catch_warnings(record=True) as caught:
                    warnings.simplefilter('always',ConvergenceWarning)
                    model.fit(x,target[:,col])
                self.fit_warnings += [str(item.message) for item in caught]
                self.models.append(model)
        elif self.kind == 'xgboost':
            from xgboost import XGBRegressor
            self.models = []
            for col in range(target.shape[1]):
                model = XGBRegressor(n_estimators=200,max_depth=3,learning_rate=.03,
                                     reg_lambda=1.,subsample=.9,n_jobs=1,random_state=self.seed)
                model.fit(x,target[:,col])
                self.models.append(model)
        else:
            import torch
            torch.set_num_threads(1)
            torch.manual_seed(self.seed)
            self.network = torch.nn.Sequential(torch.nn.Linear(x.shape[1],32),torch.nn.SiLU(),
                           torch.nn.Linear(32,32),torch.nn.SiLU(),torch.nn.Linear(32,5))
            optimizer = torch.optim.Adam(self.network.parameters(),lr=.003,weight_decay=1e-3)
            tx, ty = torch.tensor(x,dtype=torch.float32),torch.tensor(target,dtype=torch.float32)
            vx = torch.tensor(x_val,dtype=torch.float32)
            vy = torch.tensor((self._transform(y_val)-self.y_mean)/self.y_std,dtype=torch.float32)
            best, stale, state = float('inf'),0,None
            for epoch in range(1200):
                self.network.train()
                loss = torch.nn.functional.mse_loss(self.network(tx),ty)
                optimizer.zero_grad(); loss.backward(); optimizer.step()
                self.network.eval()
                with torch.no_grad():
                    value = torch.nn.functional.mse_loss(self.network(vx),vy).item()
                if value < best-1e-5:
                    best,stale,state = value,0,copy.deepcopy(self.network.state_dict())
                    self.best_epoch = epoch+1
                else:
                    stale += 1
                if stale>=100:
                    break
            self.network.load_state_dict(state)
            self.network.eval()
        self.fit_s = time.perf_counter()-start
        return self

    def predict(self,x,return_interval=False):
        x = np.atleast_2d(x)
        if self.kind == 'mlp':
            import torch
            with torch.no_grad():
                mean = self.network(torch.tensor(x,dtype=torch.float32)).numpy()
        else:
            mean = np.column_stack([m.predict(x) for m in self.models])
        values = self._inverse(mean)
        if return_interval:
            if self.kind != 'gp':
                raise ValueError('Only GP intervals are available')
            std = np.column_stack([m.predict(x,return_std=True)[1] for m in self.models])
            return values,self._inverse(mean-1.96*std),self._inverse(mean+1.96*std)
        return values
