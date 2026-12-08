# 参数来源与模型边界

阶段1输入材料、粒径、浓度、光程均为已确认的合成测试设置，见inputs中来源记录与有效配置。600 nm、1000 kg/m³、n=1.5、k=0.1不能作为真实煤样参数。新设距离、调制频率、无尘STD、采样批次数及无尘幅度均为本阶段测试假设，非论文或厂家值。

理论来源：
- Julius O. Smith《Spectral Audio Signal Processing》[正弦信号幅相估计](https://www.dsprelated.com/freebooks/sasp/Spectrum_Analysis_Sinusoids.html)：复信号幅相估计与高斯噪声框架；不提供本实验仪器参数。
- NIST James Yen《Combining Information》[逆方差加权](https://www.nist.gov/system/files/documents/2017/05/09/combine-1.pdf)：独立、同均值且方差已知时最小方差线性加权。实际观测权重含噪声，需实证比较。

自行推导：I/Q微扰的一阶相位方差σφ²≈σq²/r²，故距离方差≈K²σq²/r²。该近似限定高信噪比、恒定电子噪声及幅度与光功率成正比；不直接等同于散粒噪声主导、AGC、饱和或多径仪器。1 MHz对应约149.896 m无模糊范围由c/(2f)计算。

往返回波exp(-2βL)假定同一路径上的直达回波消光，不包含接收散射光。保持传播速度不变，未建立有效介质折射率偏差。没有失锁门限、系统偏差预测、动态跟踪或单次误差改正。

真实研究尚需核实激光波长、颗粒密度、n/k、调制频率、接收噪声标定和无尘回波随距离规律。本轮不以博士论文复现成功作为结论。
