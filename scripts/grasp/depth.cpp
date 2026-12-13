#include <librealsense2/rs.hpp>
#include <fstream>
#include <iostream>
using namespace std;
int main()try{
 rs2::context ctx;
 auto devices=ctx.query_devices();
 if(devices.size()!=1)return 2;
 auto dev=devices[0];
 auto ds=dev.first<rs2::depth_sensor>();
 auto cs=dev.first<rs2::color_sensor>();
 rs2::video_stream_profile dp,cp;
 for(auto p: ds.get_stream_profiles()){
 auto v=p.as<rs2::video_stream_profile>();
 if(v && v.width()==848&&v.height()==480&&v.format()==RS2_FORMAT_Z16&&p.fps()==15) dp=v;}
 for(auto p:cs.get_stream_profiles()){
 auto v=p.as<rs2::video_stream_profile>();
 if(v && v.width()==640&&v.height()==480&&v.format()==RS2_FORMAT_YUYV&&p.fps()==15)cp=v;}
 if(!cp||!dp){cerr<<"missing "<<bool(cp)<<bool(dp)<<endl;return 3;}
 cout.precision(10);
 for(auto p:{dp,cp}){
 auto i=p.get_intrinsics();cout<<i.fx<<" "<<i.fy<<" "<<i.ppx<<" "<<i.ppy<<" "<<i.model;
 for(auto k:i.coeffs)cout<<" "<<k;cout<<endl;}
 auto ext=dp.get_extrinsics_to(cp);
 for(auto a:ext.rotation)cout<<a<<" ";cout<<endl;
 for(auto a:ext.translation)cout<<a<<" ";cout<<endl;
 cout<<ds.get_depth_scale()<<endl;
 rs2::frame_queue q(2); ds.open(dp);ds.start(q);
 ofstream out("depth.raw",ios::binary);
 for(int j=0;j<24;j++){auto f=q.wait_for_frame(2500); if(j>=12)out.write((const char*)f.get_data(),848*480*2);}
 ds.stop();ds.close();return 0;
}catch(std::exception& e){cerr<<e.what()<<endl;return 4;}
